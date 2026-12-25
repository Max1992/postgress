param(
    [Parameter(Mandatory=$true)] [string]$ServerName,
    [Parameter(Mandatory=$true)] [string]$DatabaseName,
    [Parameter(Mandatory=$true)] [string]$UserName,
    [Parameter(Mandatory=$true)] [string]$Password,
    [Parameter(Mandatory=$true)] [string]$SqlFile
)

$FullSqlPath = (Resolve-Path $SqlFile).Path
$ParentDir = Split-Path -Path $FullSqlPath -Parent
$FileName = Split-Path -Path $FullSqlPath -Leaf

$Password = [uri]::EscapeDataString($Password)
$ConnectionString = "postgresql://${UserName}:${Password}@${ServerName}:5432/${DatabaseName}"

docker run --rm -v "${ParentDir}:/out" pg-ext update $ConnectionString "/out/$FileName"
