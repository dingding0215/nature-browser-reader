param([Parameter(Mandatory)][string]$Reader,[int]$Port=8765,[string]$Codex,[string]$ChatModel,[string]$TranslationModel,[string[]]$AddReader)
$ErrorActionPreference='Stop'
$python=(Get-Command pythonw.exe).Source
$paper=(Resolve-Path -LiteralPath $Reader).Path
$watch=Join-Path $PSScriptRoot 'watch_reader.py'
$parts=@($watch,'--reader',$paper,'--port',"$Port")
if($Codex){$parts+=@('--codex',(Resolve-Path -LiteralPath $Codex).Path,'--default','codex')}
if($ChatModel){$parts+=@('--chat-model',$ChatModel)}
if($TranslationModel){$parts+=@('--translation-provider','codex','--translation-model',$TranslationModel)}
foreach($extra in $AddReader){$parts+=@('--add-reader',(Resolve-Path -LiteralPath $extra).Path)}
if($parts -match '"'){throw 'Invalid quote in argument'}
$line=($parts | ForEach-Object {'"'+$_+'"'}) -join ' '
$link=Join-Path ([Environment]::GetFolderPath('Startup')) "Nature Reader $Port.lnk"
$shortcut=(New-Object -ComObject WScript.Shell).CreateShortcut($link)
if((Test-Path -LiteralPath $link) -and $shortcut.Arguments -ne $line){throw 'Existing shortcut differs. Reconcile the existing reader and its library before replacement.'}
if(!(Test-Path -LiteralPath $link) -and (Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue)){throw 'Port already in use. Reuse its verified supervisor or choose a free port.'}
$shortcut.TargetPath=$python
$shortcut.Arguments=$line
$shortcut.WorkingDirectory=Split-Path $paper
$shortcut.Save()
Start-Process -FilePath $python -ArgumentList $line -WorkingDirectory $shortcut.WorkingDirectory -WindowStyle Hidden
Write-Output "Startup entry $link installed. Verify both live features at http://127.0.0.1:$Port/."
