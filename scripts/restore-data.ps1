param(
    [Parameter(Mandatory=$true)] [string]$ServerName,
    [Parameter(Mandatory=$true)] [string]$DatabaseName,
    [Parameter(Mandatory=$true)] [string]$UserName,
    [Parameter(Mandatory=$true)] [string]$Password,
    [string]$SourceDir = (Get-Location).Path
)

$SourceDir = (Resolve-Path $SourceDir).Path

# Find all .csv files in the directory and build a table list from their names
$CsvFiles = Get-ChildItem -Path $SourceDir -Filter "*.csv" -File
if ($CsvFiles.Count -eq 0) {
    Write-Host "No .csv files found in '$SourceDir'." -ForegroundColor Yellow
    exit 0
}

$TempTablesFile = Join-Path $env:TEMP "pg_restore_tables_$([guid]::NewGuid().ToString('N')).txt"
$TableNames = $CsvFiles | ForEach-Object { $_.BaseName }
[System.IO.File]::WriteAllLines($TempTablesFile, $TableNames, (New-Object System.Text.UTF8Encoding $false))

$TempDir = Split-Path -Path $TempTablesFile -Parent
$TempLeaf = Split-Path -Path $TempTablesFile -Leaf

$Password = [uri]::EscapeDataString($Password)
$ConnectionString = "postgresql://${UserName}:${Password}@${ServerName}:5432/${DatabaseName}"

try {
    docker run --rm -v "${SourceDir}:/out" -v "${TempDir}:/cfg:ro" pg-ext restore-data $ConnectionString "/cfg/$TempLeaf" "/out"
}
finally {
    if (Test-Path $TempTablesFile) {
        Remove-Item -Path $TempTablesFile -Force
    }
}
