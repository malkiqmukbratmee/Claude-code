# Следи RAM паметта постоянно (Георги 24.11). На всеки 60 s пише ред в projects/ram_log.csv;
# под 4 GB свободни пише и ред „НИСКА“ в projects/ram_alert.log (трите най-лакоми процеса).
# Пуска се: powershell -NoProfile -ExecutionPolicy Bypass -File ram_watch.ps1
$proj = "C:\Users\Ink\Desktop\za edit\projects"
$log = Join-Path $proj "ram_log.csv"
$alert = Join-Path $proj "ram_alert.log"
if (-not (Test-Path $log)) { "време,свободни_GB,зает_%,най-голям" | Out-File -Encoding utf8 $log }
while ($true) {
  $os = Get-CimInstance Win32_OperatingSystem
  $free = [math]::Round($os.FreePhysicalMemory / 1MB, 1)
  $tot = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1)
  $pct = [math]::Round(100 * (1 - $free / $tot))
  $top = Get-Process | Sort-Object WorkingSet64 -Descending | Select-Object -First 3 |
    ForEach-Object { "{0} {1:N1}GB" -f $_.ProcessName, ($_.WorkingSet64 / 1GB) }
  $t = Get-Date -Format "dd.MM HH:mm:ss"
  "$t,$free,$pct,$($top[0])" | Out-File -Append -Encoding utf8 $log
  if ($free -lt 4) { "$t НИСКА RAM: свободни $free GB ($pct%) | $($top -join ' | ')" | Out-File -Append -Encoding utf8 $alert }
  Start-Sleep -Seconds 60
}
