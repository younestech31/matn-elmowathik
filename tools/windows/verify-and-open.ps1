#requires -version 5.1
<#
  مَتْن × ActaNext — تحقّق وتشغيل النسخة المحمولة على ويندوز
  ActaNext × Matn — verify and launch the portable build on Windows

  لا يحتاج صلاحيات مدير، ولا اتصالًا بالشبكة.

  أمثلة:
    powershell -ExecutionPolicy Bypass -File .\verify-and-open.ps1
    powershell -ExecutionPolicy Bypass -File .\verify-and-open.ps1 -Path D:\Matn\ActaNext-Desk-AR.html
    powershell -ExecutionPolicy Bypass -File .\verify-and-open.ps1 -CheckOnly
#>
[CmdletBinding()]
param(
  [string] $Path = '',
  [string] $Expected = '168A93639ABB649CF44092DEF913DF20C09D5596AD0C0F6BF20C6AE0CC070108',
  [switch] $CheckOnly,
  [switch] $SkipFolder,
  [switch] $Force
)

$ErrorActionPreference = 'Stop'
if ([string]::IsNullOrWhiteSpace($Path)) {
  $here = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
  $Path = Join-Path $here 'ActaNext-Desk-AR.html'
}
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

function Write-Head([string] $text) { Write-Host ''; Write-Host $text -ForegroundColor Cyan }
function Write-Ok([string] $text)   { Write-Host "  ✔ $text" -ForegroundColor Green }
function Write-Bad([string] $text)  { Write-Host "  ✖ $text" -ForegroundColor Red }
function Write-Info([string] $t)    { Write-Host "  • $t" -ForegroundColor Gray }

Write-Head 'مَتْن × ActaNext — النسخة المحمولة'

if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
  Write-Bad "لم أجد الملف: $Path"
  Write-Info 'ضع هذا السكربت في نفس مجلد ActaNext-Desk-AR.html أو مرّر -Path.'
  exit 2
}

$file = Get-Item -LiteralPath $Path
$hash = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash

Write-Info "الملف: $($file.FullName)"
Write-Info ("الحجم: {0:N0} بايت ({1:N1} MiB)" -f $file.Length, ($file.Length / 1MB))
Write-Info "التاريخ: $($file.LastWriteTime.ToString('yyyy-MM-dd HH:mm'))"
Write-Info "SHA-256: $hash"

$ok = $true
if ($file.Length -ne 4503127) { Write-Bad "الحجم غير متوقّع (المتوقع 4,503,127 بايت)"; $ok = $false }
if ($hash -ne $Expected.ToUpper()) {
  Write-Bad 'البصمة لا تطابق النسخة المنشورة.'
  Write-Info "المتوقع: $($Expected.ToUpper())"
  $ok = $false
} else {
  Write-Ok 'البصمة مطابقة للملف المنشور.'
}

# فحص كل ملفات المجلد إن وُجد SHA256.txt بجوار البرنامج
if (-not $SkipFolder) {
  $sums = Join-Path (Split-Path -Parent $file.FullName) 'SHA256.txt'
  if (Test-Path -LiteralPath $sums) {
    Write-Head 'فحص ملفات المجلد (SHA256.txt)'
    $checked = 0; $bad = 0
    foreach ($line in Get-Content -LiteralPath $sums -Encoding UTF8) {
      if ($line -match '^\s*([0-9a-fA-F]{64})\s+\*?(.+?)\s*$') {
        $want = $Matches[1].ToUpper(); $name = $Matches[2]
        $target = Join-Path (Split-Path -Parent $file.FullName) $name
        if (-not (Test-Path -LiteralPath $target)) { Write-Bad "ناقص: $name"; $bad++; continue }
        $got = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash
        if ($got -eq $want) { Write-Ok $name } else { Write-Bad "بصمة مختلفة: $name"; $bad++ }
        $checked++
      }
    }
    if ($bad -gt 0) { $ok = $false } else { Write-Info "$checked ملفًا مطابقًا" }
  } else {
    Write-Info 'لا يوجد SHA256.txt — تم تخطّي فحص المجلد.'
  }
}

if (-not $ok) {
  Write-Host ''
  Write-Host 'لا تشغّل ملفًا لم تتحقق بصمته.' -ForegroundColor Yellow
  Write-Host 'اطلب نسخة جديدة من المصدر الرسمي، أو استعمل -Force إذا كنت تفحص بناءً خاصًا بك.' -ForegroundColor Yellow
  if (-not $Force) { exit 1 }
  Write-Info 'متابعة قسرية (-Force) — أنت مسؤول عن أصل هذا الملف.'
}

if ($CheckOnly) { Write-Ok 'فحص فقط — لم يُفتح المتصفح.'; exit 0 }

# الفتح: نفضّل Chrome/Edge إن وُجدا، وإلا المتصفح الافتراضي. الملف محلي وCSP يمنع أي اتصال.
$browsers = @(
  "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
  "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
  "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
  "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
)
$browser = $browsers | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1

try {
  if ($browser) {
    Start-Process -FilePath $browser -ArgumentList @("`"$($file.FullName)`"")
    Write-Ok "فُتح في: $(Split-Path -Leaf $browser)"
  } else {
    Start-Process -FilePath $file.FullName
    Write-Ok 'فُتح في المتصفح الافتراضي.'
  }
} catch {
  Write-Bad "تعذّر الفتح تلقائيًا: $($_.Exception.Message)"
  Write-Info 'افتح الملف يدويًا بالنقر المزدوج.'
  exit 3
}

Write-Host ''
Write-Host 'تذكير:' -ForegroundColor Yellow
Write-Host '  • بيانات تدريبية مصطنعة فقط — لا بيانات زبائن حقيقية.' -ForegroundColor Yellow
Write-Host '  • الحالة في ذاكرة التبويب: إغلاقه يفقد الجلسة، فصدّر ما تحتاجه أولًا.' -ForegroundColor Yellow
Write-Host '  • لا اتصال شبكي: البرنامج يعمل بلا إنترنت بالكامل.' -ForegroundColor Yellow
exit 0
