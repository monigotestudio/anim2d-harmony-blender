# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Monigotes Estudio 2.0 <info@monigotestudio.com>
# Instalador Anim2D (Windows). Probado en Harmony 24 + Blender 5.3 (Windows 11).
# Uso, desde PowerShell en esta carpeta:  powershell -ExecutionPolicy Bypass -File .\install_windows.ps1
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$pref = Join-Path $env:APPDATA "Toon Boom Animation"
Write-Host "== Anim2D: instalacion en Windows =="
$dirs = @(Get-ChildItem -Path "$pref\Toon Boom Harmony*" -Directory -ErrorAction SilentlyContinue |
          ForEach-Object { Get-ChildItem -Path $_.FullName -Directory -Filter "*-scripts" })
if ($dirs.Count -eq 0) { Write-Host "No encuentro la carpeta de scripts de Harmony en $pref. Abre Harmony una vez y repite."; Read-Host "Enter para salir"; exit 1 }
if ($dirs.Count -eq 1) { $dest = $dirs[0].FullName } else {
  for ($i=0; $i -lt $dirs.Count; $i++) { Write-Host ("  {0}) {1}" -f ($i+1), $dirs[$i].FullName) }
  $n = [int](Read-Host "Elige numero"); $dest = $dirs[$n-1].FullName }
Write-Host "Destino: $dest"

$ver = ([regex]::Match((Split-Path $dest -Leaf), '^\d{2}')).Value   # 2400-scripts -> 24
$hcand = Get-ChildItem "C:\Program Files*\Toon Boom Animation\Toon Boom Harmony*\win64\bin\Harmony*.exe" -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -notmatch "Server|Batch|Control" }
# prefiere la version de Harmony que coincide con la carpeta de scripts elegida
$hbin = $hcand | Where-Object { $_.FullName -match "Harmony $ver" } | Sort-Object FullName | Select-Object -Last 1
if (-not $hbin) { $hbin = $hcand | Sort-Object FullName | Select-Object -Last 1 }
$bbin = Get-ChildItem "C:\Program Files\Blender Foundation\Blender *\blender.exe" -ErrorAction SilentlyContinue | Sort-Object FullName | Select-Object -Last 1
$hpath = if ($hbin) { $hbin.FullName } else { Read-Host "No encuentro Harmony. Ruta del .exe (Enter = vacio)" }
$bpath = if ($bbin) { $bbin.FullName } else { Read-Host "No encuentro Blender. Ruta de blender.exe (Enter = vacio)" }
Write-Host "Harmony: $hpath"; Write-Host "Blender: $bpath"

New-Item -ItemType Directory -Force -Path "$dest\script-icons" | Out-Null
Copy-Item "$here\harmony\*.js" $dest -Force
Copy-Item "$here\blender\*.py" $dest -Force
Copy-Item "$here\harmony\script-icons\*.png" "$dest\script-icons" -Force
$imp = (Join-Path $dest "harmony_gp_import.py")
# en JavaScript las barras invertidas hay que escaparlas: se usan barras normales
$h = $hpath -replace '\\','/'; $b = $bpath -replace '\\','/'; $i = $imp -replace '\\','/'
# UTF-8 sin BOM (Harmony lee los .js como texto plano)
$utf8 = New-Object System.Text.UTF8Encoding $false
foreach ($f in "Anim2D_ExportSetup.js","Anim2D_OpenInBlender.js") {
  $p = Join-Path $dest $f
  $t = [System.IO.File]::ReadAllText($p, $utf8).Replace("__HARMONY_BIN__",$h).Replace("__BLENDER_BIN__",$b).Replace("__IMPORTER__",$i)
  [System.IO.File]::WriteAllText($p, $t, $utf8)
}
$bl = Join-Path $dest "buttonlist.xml"
if (-not (Test-Path $bl)) { Copy-Item "$here\harmony\buttonlist.xml" $bl } else {
  $x = Get-Content $bl -Raw
  foreach ($fn in "Anim2D_ExportSetup","Anim2D_ExportDrawings","Anim2D_OpenInBlender","Anim2D_ExportRemove") {
    if ($x -notmatch "file=`"$fn.js`"") { $x = $x -replace "</Scripts>", " <Script function=`"$fn`" icon=`"$fn`" file=`"$fn.js`"/>`n</Scripts>" }
  }
  Set-Content $bl $x
}
Write-Host "`nListo. Reinicia Harmony y activa la barra de scripts (Ventanas > Barras de herramientas)."
Read-Host "Enter para cerrar"
