#!/usr/bin/env bash
# WPF reads font files from %WINDIR%\Fonts directly and aborts at the first window
# ("FontFamily.get_FirstFontFamily") when that folder is empty, which it is in a
# fresh Wine prefix. Copy free fonts there and register them.
set -euo pipefail

fonts_dir="$WINEPREFIX/drive_c/windows/Fonts"
mkdir -p "$fonts_dir"

sources=(
  /opt/wine-stable/share/wine/fonts/tahoma.ttf
  /opt/wine-stable/share/wine/fonts/tahomabd.ttf
  /opt/wine-stable/share/wine/fonts/marlett.ttf
  /opt/wine-stable/share/wine/fonts/symbol.ttf
  /usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf
  /usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf
  /usr/share/fonts/truetype/liberation/LiberationSans-Italic.ttf
  /usr/share/fonts/truetype/liberation/LiberationSans-BoldItalic.ttf
  /usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf
  /usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf
  /usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf
  /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf
  /usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf
)

reg_file="$(mktemp --suffix=.reg)"
{
  printf 'Windows Registry Editor Version 5.00\r\n\r\n'
  printf '[HKEY_LOCAL_MACHINE\\Software\\Microsoft\\Windows NT\\CurrentVersion\\Fonts]\r\n'
  for source in "${sources[@]}"; do
    name="$(basename "$source")"
    cp -f "$source" "$fonts_dir/$name"
    printf '"%s (TrueType)"="%s"\r\n' "${name%.ttf}" "$name"
  done
  printf '\r\n[HKEY_CURRENT_USER\\Software\\Wine\\Fonts\\Replacements]\r\n'
  for family in "Segoe UI" "Arial" "Microsoft Sans Serif" "MS Shell Dlg" "MS Shell Dlg 2" "Verdana" "Calibri"; do
    printf '"%s"="Liberation Sans"\r\n' "$family"
  done
  printf '"Times New Roman"="Liberation Serif"\r\n'
  printf '"Courier New"="Liberation Mono"\r\n'
} > "$reg_file"

wine regedit /S "$reg_file"
wineserver -w
rm -f "$reg_file"
