# Връзка с youtube-factory

motion-docs сменя **само сглобяването на дългото видео**. Всичко преди него (Notion, войс, рязане, снимки, идентичност) и след него (описание, качване, шортове, Notion отметки, чистене) остава същото.

## Какво се сменя

| Стъпка във фабриката | Досега | С motion-docs |
|---|---|---|
| B.4 / H.4 Снимки | снимка за всяко изречение | снимки за ~60% от изреченията; останалите са графика, с по-малко търсения |
| B.5 Draft (Mac) | CapCut slideshow на бял фон | `scenes.json` → `motion.py render` (без CapCut, без export queue, без да се взима мишката) |
| H.5 Дълго видео (облак) | `render_long.py plan.json` | `motion.py render scenes.json` (или `upgrade_plan.py` върху стария план) |
| B.6 Абонирай се | `add_subscribe.py` в CapCut | сцена `subscribe` със същия зелен клип (`subscribe_clip` + `subscribe_green: true`) |
| B.7 QA | `review.py` лист | `motion.py sheet` преди рендера + кадри от готовото видео след него |
| B.8 Export | export_queue през CapCut | готовият mp4 отива направо в `~/Downloads/01 Готови видеа/` (`"out"` в плана) |

CapCut остава резерва: `motion.py clips scenes.json` прави всяка сцена отделен mp4 клип, който може да се сложи в CapCut на ръка.

## Текст за добавяне в youtube-factory/SKILL.md

Сложи го като нов раздел след „H. Cloud session“:

```markdown
## I. Motion стил (по подразбиране за дългите видеа)

Дългото видео се сглобява със skill-а `motion-docs`, а не като слайдшоу на бял фон.
1. След B.4 / H.4 прочети `motion-docs/references/directing.md` и напиши `scenes.json` до проекта
   (или `upgrade_plan.py plan.json`, после смени част от снимките с графики).
2. `motion.py check scenes.json` → `motion.py sheet scenes.json` (огледай листа) → `motion.py render scenes.json`.
   Пусни го с `uv run --with pillow --with numpy python <motion-docs>/engine/motion.py ...`.
3. `"out"` в плана е `~/Downloads/01 Готови видеа/<ПРЕФИКС> - <Заглавие>.mp4` (на Mac) или до проекта (в облака).
4. Акцентът е по канала (`motion-docs/references/channels.md`).
5. Главите в описанието са времената на `chapter` сцените.
6. CapCut и export_queue остават само за ръчни поправки (`motion.py clips`).
Снимки има за ~60% от изреченията; на останалите се слагат година, число, дума, хронология или икони.
```

## Шортове

Шортовете се режат от готовото дълго видео (`pipeline/shorts/shorts.py` / `render_short.py`), значи сами наследяват новия вид. Червеното заглавие и субтитрите на шортовете не се пипат.
