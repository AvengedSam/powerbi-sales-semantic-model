<#
.SYNOPSIS
    Runs Microsoft's Best Practice Analyzer rules against a TMDL semantic model and fails on any violation.

.DESCRIPTION
    Tabular Editor 2's command line cannot open a TMDL folder directly, so the model is first read with the
    Tabular Object Model (TmdlSerializer) and written out as a temporary .bim file. Rules a model marks as
    deliberate exceptions (BestPracticeAnalyzer_IgnoreRules annotations) are honoured by Tabular Editor.
    Runs in Windows PowerShell 5.1, because Tabular Editor 2 and its TOM libraries target .NET Framework.

.EXAMPLE
    powershell -File ci/Invoke-BestPracticeAnalyzer.ps1 -ModelFolder "Larkspur Sales.SemanticModel/definition" -TabularEditorFolder te -RulesFile BPARules.json
#>
param(
    [Parameter(Mandatory)][string]$ModelFolder,
    [Parameter(Mandatory)][string]$TabularEditorFolder,
    [Parameter(Mandatory)][string]$RulesFile
)
$ErrorActionPreference = 'Stop'

$tomAssembly = Join-Path $TabularEditorFolder 'Microsoft.AnalysisServices.Tabular.dll'
Add-Type -Path (Join-Path $TabularEditorFolder 'Microsoft.AnalysisServices.Core.dll')
Add-Type -Path $tomAssembly

$database = [Microsoft.AnalysisServices.Tabular.TmdlSerializer]::DeserializeDatabaseFromFolder((Resolve-Path $ModelFolder).Path)
if ([string]::IsNullOrWhiteSpace($database.Name)) { $database.Name = 'Model' }
$bim = Join-Path ([IO.Path]::GetTempPath()) 'model-for-bpa.bim'
[IO.File]::WriteAllText($bim, [Microsoft.AnalysisServices.Tabular.JsonSerializer]::SerializeDatabase($database))
Write-Host "Model read from TMDL: $($database.Model.Tables.Count) tables, $(($database.Model.Tables | ForEach-Object { $_.Measures.Count } | Measure-Object -Sum).Sum) measures"

$log = Join-Path ([IO.Path]::GetTempPath()) 'bpa-output.txt'
$process = Start-Process -FilePath (Join-Path $TabularEditorFolder 'TabularEditor.exe') `
    -ArgumentList "`"$bim`" -A `"$((Resolve-Path $RulesFile).Path)`"" `
    -RedirectStandardOutput $log -NoNewWindow -Wait -PassThru
$violations = @(Get-Content $log | Where-Object { $_ -match 'violates rule' })

foreach ($line in $violations) { Write-Host "::error title=Best Practice Analyzer::$line" }
Write-Host "Best Practice Analyzer: $($violations.Count) violation(s) (Tabular Editor exit code $($process.ExitCode))"
if ($violations.Count -gt 0) { exit 1 }
