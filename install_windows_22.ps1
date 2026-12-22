# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Monigotes Estudio 2.0 <info@monigotestudio.com>
# Instalador Anim2D para Harmony 22 (Windows). Independiente de install_windows.ps1: no toca los scripts Anim2D_*.
# Uso, desde PowerShell en esta carpeta:  powershell -ExecutionPolicy Bypass -File .\install_windows_22.ps1
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$pref = Join-Path $env:APPDATA "Toon Boom Animation"
Write-Host "== Anim22: instalacion para Harmony 22 en Windows =="
$dest = Get-ChildItem -Path "$pref\Toon Boom Harmony*" -Directory -ErrorAction SilentlyContinue |
        ForEach-Object { Join-Path $_.FullName "2200-scripts" } | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $dest) {
  $cand = Get-ChildItem -Path "$pref\Toon Boom Harmony*" -Directory -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($cand) { $dest = Join-Path $cand.FullName "2200-scripts"; New-Item -ItemType Directory -Force -Path $dest | Out-Null }
  else { Write-Host "No encuentro $pref\Toon Boom Harmony*. Abre Harmony 22 una vez y repite."; Read-Host "Enter para salir"; exit 1 }
}
Write-Host "Destino: $dest"

$bbin = Get-ChildItem "C:\Program Files\Blender Foundation\Blender *\blender.exe" -ErrorAction SilentlyContinue | Sort-Object FullName | Select-Object -Last 1
$bpath = if ($bbin) { $bbin.FullName } else { Read-Host "No encuentro Blender. Ruta de blender.exe" }
Write-Host "Blender: $bpath"

New-Item -ItemType Directory -Force -Path "$dest\script-icons" | Out-Null
Copy-Item "$here\harmony\v22\*.js" $dest -Force
Copy-Item "$here\harmony\v22\script-icons\*.png" "$dest\script-icons" -Force
foreach ($f in "anim22_build.py","harmony_scene_to_blend.py","harmony_xstage.py") { Copy-Item "$here\blender\$f" $dest -Force }
$b = $bpath -replace '\\','/'; $i = (Join-Path $dest "anim22_build.py") -replace '\\','/'
$utf8 = New-Object System.Text.UTF8Encoding $false
$p = Join-Path $dest "Anim22_Blender.js"
$t = [System.IO.File]::ReadAllText($p, $utf8).Replace("__BLENDER_BIN__",$b).Replace("__BUILDER__",$i)
[System.IO.File]::WriteAllText($p, $t, $utf8)

$bl = Join-Path $dest "buttonlist.xml"
if (-not (Test-Path $bl)) { Copy-Item "$here\harmony\v22\buttonlist.xml" $bl } else {
  $x = Get-Content $bl -Raw
  foreach ($fn in "Anim22_Export","Anim22_Blender") {
    if ($x -notmatch "file=`"$fn.js`"") { $x = $x -replace "</Scripts>", " <Script function=`"$fn`" icon=`"$fn`" file=`"$fn.js`"/>`n</Scripts>" }
  }
  Set-Content $bl $x
}
Write-Host "`nListo. Reinicia Harmony 22 y activa la barra de scripts (Ventana > Barras de herramientas > Scripts)."
Read-Host "Enter para cerrar"
