"""Whisper large-v3-turbo на видеокартата през DirectML (25.11: Smart App Control блокира ctranslate2, numba и CUDA torch;
torch-directml минава). Думи с времена както в openai-whisper: кръстосано внимание на alignment heads + DTW.

Върви с отделен Python 3.12 (torch-directml няма за 3.14) и пакети в %LOCALAPPDATA%\\ytf_dml:
    uv pip install --python <python3.12> --target %LOCALAPPDATA%\\ytf_dml torch-directml "transformers<5" numpy
Интерфейс: transcribe(audio, language="bg", ...) → като faster-whisper/mlx ({"text","segments":[{"words":[...]}]}).

Две капани на DirectML (RTX 3050 Ti 4 GB), намерени на 25.11:
- fp16 енкодерът натрупва грешка (DirectML събира във fp16) → декодерът вади само „!!!“. Затова всичко е fp32.
- целият fp32 енкодер (2.5 GB) на картата смята грешно от слой ~14 нататък (без съобщение за грешка).
  Затова на картата стоят само първите RES слоя, а останалите минават през един слот, в който тежестите се копират.
  Резултатът съвпада с процесора (средна разлика 1e-5), ~1.7 s за 30 s прозорец.
"""
import copy
import os
import sys

os.environ.setdefault("HF_HUB_OFFLINE", "1")
import numpy as np
import torch
import torch.nn.functional as F
import torch_directml
from transformers import WhisperForConditionalGeneration, WhisperProcessor
from transformers.modeling_outputs import BaseModelOutput

NAME = os.environ.get("YTF_WHISPER_MODEL_HF", "openai/whisper-large-v3-turbo")
BEAMS = int(os.environ.get("YTF_WHISPER_BEAMS", "1"))
RES = int(os.environ.get("YTF_DML_RESIDENT", "12"))
CACHE = os.environ.get("YTF_DML_CACHE", "1") == "1"
_S = {}


def _load():
    if not _S:
        dev = torch_directml.device()
        proc = WhisperProcessor.from_pretrained(NAME)
        m = WhisperForConditionalGeneration.from_pretrained(NAME, torch_dtype=torch.float32, attn_implementation="sdpa").eval()
        E = m.model.encoder
        dc = copy.deepcopy(m.config); dc._attn_implementation = "eager"  # декодерът eager: дава кръстосаното внимание
        for L in m.model.decoder.layers:
            L.self_attn.config = dc; L.encoder_attn.config = dc
        m.model.decoder.config = dc  # иначе causal маската се строи за sdpa (няма маска) и eager слоевете виждат бъдещето
        m.model.decoder.to(dev); m.proj_out.to(dev)
        E.conv1.to(dev); E.conv2.to(dev)  # първият параметър на модела е тук: generate слага токените на m.device
        _S.update(dev=dev, proc=proc, m=m,
                  c1=E.conv1, c2=E.conv2,
                  pos=E.embed_positions.weight.detach().clone().to(dev), ln=copy.deepcopy(E.layer_norm).to(dev),
                  res=[copy.deepcopy(L).to(dev) for L in E.layers[:RES]], slot=copy.deepcopy(E.layers[0]).to(dev),
                  sds=[L.state_dict() for L in E.layers])
        print("whisper: directml", torch_directml.device_name(0), file=sys.stderr)
    return _S


def _encode(f):
    S = _S
    h = F.gelu(S["c2"](F.gelu(S["c1"](f)))).permute(0, 2, 1) + S["pos"]
    for i in range(len(S["sds"])):
        if i < len(S["res"]):
            h = S["res"][i](h, None, layer_head_mask=None)[0]
        else:
            S["slot"].load_state_dict(S["sds"][i])
            h = S["slot"](h, None, layer_head_mask=None)[0]
    return S["ln"](h)


def _median_filter(x, w=7):
    p = w // 2
    y = np.pad(x, [(0, 0)] * (x.ndim - 1) + [(p, p)], mode="reflect")
    return np.median(np.lib.stride_tricks.sliding_window_view(y, w, axis=-1), axis=-1)


def _dtw(x):
    """Като dtw_cpu в openai-whisper (векторизирано по диагонали не трябва: матриците са малки)."""
    N, M = x.shape
    cost = np.full((N + 1, M + 1), np.inf); cost[0, 0] = 0
    trace = -np.ones((N + 1, M + 1), dtype=np.int8)
    for j in range(1, M + 1):
        for i in range(1, N + 1):
            c0, c1, c2 = cost[i - 1, j - 1], cost[i - 1, j], cost[i, j - 1]
            if c0 < c1 and c0 < c2:
                c, t = c0, 0
            elif c1 < c0 and c1 < c2:
                c, t = c1, 1
            else:
                c, t = c2, 2
            cost[i, j] = x[i - 1, j - 1] + c; trace[i, j] = t
    i, j = N, M
    trace[0, :] = 2; trace[:, 0] = 1
    res = []
    while i > 0 or j > 0:
        res.append((i - 1, j - 1))
        t = trace[i, j]
        if t == 0:
            i -= 1; j -= 1
        elif t == 1:
            i -= 1
        else:
            j -= 1
    res = np.array(res[::-1])
    return res[:, 0], res[:, 1]


def transcribe(audio, path_or_hf_repo=None, language="bg", condition_on_previous_text=False, temperature=0.0,
               word_timestamps=True, initial_prompt=None, verbose=None, **kw):
    S = _load(); m, tok, dev = S["m"], S["proc"].tokenizer, S["dev"]
    audio = np.asarray(audio, dtype=np.float32)
    f = S["proc"](audio, sampling_rate=16000, return_tensors="pt").input_features.to(dev)
    with torch.no_grad():
        enc = _encode(f)
        # собствен алчен декодер: generate() на DirectML връща само „!“ (маските на logits процесорите се чупят),
        # затова логитите се маскират на процесора (51866 числа на стъпка, нищо).
        eot = tok.convert_tokens_to_ids("<|endoftext|>")
        sot_seq = [tok.convert_tokens_to_ids(t) for t in ("<|startoftranscript|>", f"<|{language}|>", "<|transcribe|>")]
        prompt = sot_seq + [tok.convert_tokens_to_ids("<|notimestamps|>")]
        gc = m.generation_config
        sup = torch.zeros(m.proj_out.out_features, dtype=torch.bool)
        sup[eot + 1:] = True  # служебни токени и времена
        sup[list(gc.suppress_tokens or [])] = True
        def decode(temp, gen):
            text_tokens, looped = [], False
            cache = None
            if CACHE:
                from transformers import DynamicCache, EncoderDecoderCache
                cache = EncoderDecoderCache(DynamicCache(), DynamicCache())
            for step in range(220):
                if cache is None:
                    ids_t = torch.tensor([prompt + text_tokens]).to(dev)  # torch.tensor(..., device=dml) обърква int64
                    hid = m.model.decoder(input_ids=ids_t, encoder_hidden_states=enc, use_cache=False).last_hidden_state[:, -1]
                else:
                    new = prompt if step == 0 else text_tokens[-1:]
                    p0 = 0 if step == 0 else len(prompt) + len(text_tokens) - 1
                    o = m.model.decoder(input_ids=torch.tensor([new]).to(dev), encoder_hidden_states=enc, past_key_values=cache,
                                        use_cache=True, cache_position=torch.arange(p0, p0 + len(new)).to(dev))
                    cache = o.past_key_values
                    hid = o.last_hidden_state[:, -1]
                lg = m.proj_out(hid)[0].cpu().float()
                lg[sup] = -np.inf
                if step == 0:
                    lg[list(gc.begin_suppress_tokens or [])] = -np.inf
                nxt = int(lg.argmax()) if temp == 0 else int(torch.multinomial(torch.softmax(lg / temp, -1), 1, generator=gen))
                if nxt == eot:
                    break
                text_tokens.append(nxt)
                if len(text_tokens) >= 12 and text_tokens[-6:] == text_tokens[-12:-6]:  # зацикляне
                    looped = True
                    break
            return text_tokens, looped

        # като whisper: при зацикляне или compression ratio > 2.4 опитва пак с температура 0.2, 0.4, 0.6
        import zlib
        gen = torch.Generator().manual_seed(0)
        for temp in (0.0, 0.2, 0.4, 0.6):
            text_tokens, looped = decode(temp, gen)
            b = tok.decode(text_tokens).encode("utf-8")
            if not looped and (len(b) < 40 or len(b) / len(zlib.compress(b)) <= 2.4):
                break
        if not text_tokens:
            return {"text": "", "segments": [], "language": language}
        tokens = prompt + text_tokens + [eot]
        out = m.model.decoder(input_ids=torch.tensor([tokens]).to(dev), encoder_hidden_states=enc, output_attentions=True)
        w = torch.stack([out.cross_attentions[l][0, h] for l, h in m.generation_config.alignment_heads]).cpu().numpy()
    w = w[:, :, : (len(audio) // 160) // 2]
    w = (w - w.mean(axis=-2, keepdims=True)) / np.maximum(w.std(axis=-2, keepdims=True), 1e-9)
    w = _median_filter(w, 7).mean(axis=0)
    ti, tm = _dtw(-w[len(sot_seq):-1].astype(np.float64))  # редовете: notimestamps + текстовите токени
    jump_times = tm[np.pad(np.diff(ti), (1, 0), constant_values=1).astype(bool)] / 50.0
    words, cur = [], []
    for t in text_tokens:  # нов токен с интервал отпред = нова дума
        if cur and tok.decode([t]).startswith(" "):
            words.append(cur); cur = []
        cur.append(t)
    if cur:
        words.append(cur)
    b = np.pad(np.cumsum([len(x) for x in words]), (1, 0))
    res = []
    for k, wt in enumerate(words):
        st = float(jump_times[b[k]]); en = float(jump_times[min(b[k + 1], len(jump_times) - 1)])
        res.append({"word": tok.decode(wt), "start": st, "end": max(en, st), "probability": 1.0})
    text = "".join(x["word"] for x in res)
    return {"text": text, "segments": [{"id": 0, "start": res[0]["start"], "end": res[-1]["end"], "text": text, "words": res}],
            "language": language}
