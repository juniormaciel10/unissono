<#
.SYNOPSIS
  Instalador do Uníssono, em um comando. Pode rodar de novo quantas vezes quiser: o que já está pronto fica.

.DESCRIPTION
  Na pasta do projeto, no PowerShell 5 ou mais novo:
    powershell -ExecutionPolicy Bypass -File instalar.ps1

  O que faz (cada passo confere antes e pula o que já está pronto):
    1. Python 3.12 ou mais novo (instala pelo winget, só para este usuário, se faltar);
    2. o ambiente .venv com o pacote e as versões travadas (requirements.txt), com os comandos unissono e som;
    3. o ffmpeg (winget Gyan.FFmpeg);
    4. o svcl da NirSoft em ferramentas\, conferido pelo SHA-256 de ferramentas\svcl.sha256 (não usa se não bater);
    5. o cabo virtual VB-CABLE, só se você aceitar (pede administrador e às vezes reinício; nunca vira o aparelho padrão);
    6. a regra do firewall só para a rede privada, para o programa que roda o ligar (o python.exe do .venv e o
       python.exe real por trás dele), nas portas do casa.json (sem ele, as do casa.exemplo.json); rede Pública só avisa;
    7. a skill na pasta de skills do agente (~\.pi\agent\skills\unissono e, se existir, ~\.claude\skills\unissono);
    8. o autoteste (unissono verificar, se existir; senão, as importações).

  -Desinstalar   tira o que o instalador pôs (as regras do firewall só as que ele criou), devolve o app de música ao
                 aparelho padrão (pelo svcl) e só apaga a configuração da casa (casa.json, estado.json, eq.json,
                 local\, registro\) se você disser que sim.
  -SemPerguntas  não pergunta nada: fica com a resposta padrão de cada pergunta. O cabo virtual só entra com
                 -CaboVirtual (o consentimento dado de antemão); a configuração da casa nunca é apagada.
  -CaboVirtual   aceita o cabo virtual sem perguntar.
  -SemCaboVirtual  não oferece o cabo virtual.
  -Simular       só mostra os passos; não instala, não baixa e não muda nada.
#>
[CmdletBinding()]
param(
    [switch]$Desinstalar,
    [switch]$SemPerguntas,
    [switch]$CaboVirtual,
    [switch]$SemCaboVirtual,
    [switch]$Simular
)
Set-StrictMode -Version 2
$ErrorActionPreference = 'Stop'

# O Windows PowerShell 5.1 aberto de dentro do PowerShell 7 herda o PSModulePath do 7 e não carrega os próprios
# módulos (Get-AuthenticodeSignature, Get-FileHash...). Volta ao caminho do 5.1.
$ConsertoModulos = @'
if ($PSVersionTable.PSVersion.Major -le 5) {
    $env:PSModulePath = (($env:PSModulePath -split ';') | Where-Object { $_ -and $_ -notmatch '\\Documents\\PowerShell\\|\\Program Files\\PowerShell\\|microsoft\.powershell_' }) -join ';'
}
'@
. ([ScriptBlock]::Create($ConsertoModulos))
if ($PSVersionTable.PSVersion.Major -lt 5) { throw 'O instalador precisa do PowerShell 5 ou mais novo.' }

$Raiz     = $PSScriptRoot
$Venv     = Join-Path $Raiz '.venv'
$Py       = Join-Path $Venv 'Scripts\python.exe'
$Comando  = Join-Path $Venv 'Scripts\unissono.exe'
$Ferr     = Join-Path $Raiz 'ferramentas'
$Svcl     = Join-Path $Ferr 'svcl.exe'
$EstadoArq = Join-Path $Ferr 'instalado.json'   # o que este instalador pôs (para o -Desinstalar tirar só isso)
# A pasta da casa (casa.json, estado.json, eq.json, registro\): a do projeto, ou UNISSONO_CASA (como no som/comum.py).
$CasaDir  = if ($env:UNISSONO_CASA) { $env:UNISSONO_CASA } else { $Raiz }
$CasaArq  = Join-Path $CasaDir 'casa.json'
$PythonWinget = 'Python.Python.3.13'
$UrlSvcl   = 'https://www.nirsoft.net/utils/svcl-x64.zip'
$UrlCabo   = 'https://download.vb-audio.com/Download_CABLE/VBCABLE_Driver_Pack46.zip'
$AssinaturaCabo = 'BUREL VINCENT'
$Falhas = New-Object System.Collections.ArrayList

# ------------------------------------------------------------------ ajudantes

function Dizer([string]$t) { Write-Host $t }
function Passo([string]$t) { Write-Host ''; Write-Host "==> $t" -ForegroundColor Cyan }
function Falhou([string]$t) { [void]$Falhas.Add($t); Write-Host "  FALHOU: $t" -ForegroundColor Yellow }

# Faz a ação, ou só mostra no -Simular.
function Fazer([string]$descricao, [scriptblock]$acao) {
    if ($Simular) { Dizer "  [simular] $descricao"; return }
    Dizer "  $descricao"
    & $acao
}

# Pergunta sim/não. -SemPerguntas e -Simular ficam com o padrão.
function Perguntar([string]$texto, [bool]$padrao) {
    $sn = if ($padrao) { '[S/n]' } else { '[s/N]' }
    if ($SemPerguntas -or $Simular) {
        $r = if ($padrao) { 'sim' } else { 'não' }
        Dizer "  ? $texto $sn -> $r (sem perguntar)"
        return $padrao
    }
    if ([Console]::IsInputRedirected) {
        $r = if ($padrao) { 'sim' } else { 'não' }
        Dizer "  ? $texto $sn -> $r (sem teclado: fica o padrão)"
        return $padrao
    }
    while ($true) {
        $r = "$(Read-Host "  ? $texto $sn")".Trim().ToLower()
        if ($r -eq '') { return $padrao }
        if ($r -in @('s', 'sim', 'y', 'yes')) { return $true }
        if ($r -in @('n', 'nao', 'não', 'no')) { return $false }
    }
}

function LerEstado {
    $h = @{}
    if (Test-Path $EstadoArq) {
        $o = Get-Content $EstadoArq -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($p in $o.PSObject.Properties) { $h[$p.Name] = $p.Value }
    }
    return $h
}
function Marcar([string]$chave, $valor) {
    if ($Simular) { return }
    $e = LerEstado
    if ($null -eq $valor) { $e.Remove($chave) } else { $e[$chave] = $valor }
    New-Item -ItemType Directory -Force -Path $Ferr | Out-Null
    ($e | ConvertTo-Json -Depth 6) | Set-Content -Path $EstadoArq -Encoding UTF8
}

function EAdmin {
    $id = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
    return $id.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

# Roda um trecho de PowerShell como administrador (o Windows pergunta). Devolve o código de saída.
function ComoAdmin([string]$titulo, [string]$codigo) {
    $tmp = Join-Path $env:TEMP ('unissono-admin-' + [guid]::NewGuid().ToString('N') + '.ps1')
    Set-Content -Path $tmp -Encoding UTF8 -Value ($ConsertoModulos + "`r`n`$ErrorActionPreference = 'Stop'`r`n" + $codigo)
    try {
        if (EAdmin) {
            & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $tmp | Out-Host
            return $LASTEXITCODE
        }
        Dizer "  (o Windows vai pedir permissão de administrador: $titulo)"
        $p = Start-Process powershell.exe -Verb RunAs -Wait -PassThru -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$tmp`""
        return $p.ExitCode
    } catch {
        Dizer "  administrador recusado ou falhou: $($_.Exception.Message)"
        return 1
    } finally {
        Remove-Item $tmp -ErrorAction SilentlyContinue
    }
}

# Programa de fora: a saída vai à tela; devolve o código de saída.
function Rodar([string]$exe, [string[]]$argumentos) {
    $ErrorActionPreference = 'Continue'
    & $exe @argumentos | Out-Host
    return $LASTEXITCODE
}

function AtualizarPath {
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
}

function TemWinget { return [bool](Get-Command winget.exe -CommandType Application -ErrorAction SilentlyContinue) }
function UsarWinget([string]$acao, [string]$id) {
    $a = @($acao, '--id', $id, '-e', '--silent', '--accept-source-agreements')
    if ($acao -eq 'install') { $a += @('--accept-package-agreements') }
    if ($id -like 'Python.*' -and $acao -eq 'install') { $a += @('--scope', 'user') }
    return (Rodar 'winget.exe' $a)
}

function Baixar([string]$url, [string]$destino) {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    $pp = $ProgressPreference; $ProgressPreference = 'SilentlyContinue'
    try { Invoke-WebRequest -Uri $url -OutFile $destino -UseBasicParsing } finally { $ProgressPreference = $pp }
}

# Hash esperado de um arquivo, lido de um .sha256 (linhas '<hash>  <nome>'; '#' é comentário).
function HashEsperado([string]$arquivoSha, [string]$nome) {
    if (-not (Test-Path $arquivoSha)) { return $null }
    foreach ($l in Get-Content $arquivoSha -Encoding UTF8) {
        if ($l -match '^\s*([0-9a-fA-F]{64})\s+\*?(\S+)\s*$' -and $Matches[2] -eq $nome) { return $Matches[1].ToLower() }
    }
    return $null
}
function HashConfere([string]$arquivo, [string]$esperado) {
    if (-not $esperado -or -not (Test-Path $arquivo)) { return $false }
    return ((Get-FileHash -Path $arquivo -Algorithm SHA256).Hash.ToLower() -eq $esperado)
}

# Python que serve (3.12 ou mais novo; numpy 2.5.5 pede 3.12). Devolve o caminho ou $null.
function PythonServe([string]$exe, [string[]]$pre) {
    try {
        $ErrorActionPreference = 'Continue'
        $o = & $exe @pre -c "import sys; print(sys.executable if sys.version_info >= (3, 12) else '')" 2>$null
        if ($LASTEXITCODE -eq 0 -and $o) { $x = ($o | Select-Object -Last 1).ToString().Trim(); if ($x) { return $x } }
    } catch { }
    return $null
}
function AcharPython {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($v in @('3.15', '3.14', '3.13', '3.12')) { $r = PythonServe 'py' @("-$v"); if ($r) { return $r } }
    }
    $cands = @()
    $cands += @(Get-Command python -All -ErrorAction SilentlyContinue | ForEach-Object { $_.Source })
    $cands += @(Get-ChildItem -Path "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe", "$env:ProgramFiles\Python3*\python.exe", 'C:\Python3*\python.exe' -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
    foreach ($c in $cands) {
        if ($c -and $c -notmatch 'WindowsApps') { $r = PythonServe $c @(); if ($r) { return $r } }
    }
    return $null
}

function CaboPresente {
    $a = @(Get-CimInstance Win32_SoundDevice -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'VB-Audio Virtual Cable' })
    $b = @(Get-PnpDevice -Class AudioEndpoint -PresentOnly -ErrorAction SilentlyContinue | Where-Object { $_.FriendlyName -match 'CABLE (Input|Output)' })
    return (($a.Count + $b.Count) -gt 0)
}

# Os aparelhos padrão do Windows (saída e entrada, nos 3 papéis), lidos pelo svcl, para devolver depois.
$Papeis = @{ 'Default' = '0'; 'Default Multimedia' = '1'; 'Default Communications' = '2' }
# O svcl só roda com o hash conferido (ferramentas\svcl.sha256).
$HashSvclExe = HashEsperado (Join-Path $Ferr 'svcl.sha256') 'svcl.exe'
function SvclOk { return (HashConfere $Svcl $HashSvclExe) }
function PadroesSvcl {
    if (-not (SvclOk)) { return @() }
    $csv = Join-Path $env:TEMP "unissono-svcl-$PID.csv"
    Start-Process -FilePath $Svcl -ArgumentList "/scomma `"$csv`"" -Wait -WindowStyle Hidden
    if (-not (Test-Path $csv)) { return @() }
    $r = @()
    foreach ($l in (Import-Csv -Path $csv -Encoding UTF8)) {
        if ($l.Type -ne 'Device') { continue }
        foreach ($k in $Papeis.Keys) {
            if ($l.$k) { $r += [pscustomobject]@{ Id = $l.'Command-Line Friendly ID'; Direcao = $l.Direction; Papel = $Papeis[$k] } }
        }
    }
    Remove-Item $csv -ErrorAction SilentlyContinue
    return $r
}
# O cabo virtual nunca fica como aparelho padrão: onde ele virou o padrão (saída ou entrada, em qualquer papel),
# volta o que era antes ($antes, salvo antes de instalar). Sem o registro, avisa para escolher outro.
function DevolverPadroes($antes) {
    if (-not (SvclOk)) {
        if (CaboPresente) { Dizer '  sem o svcl conferido não dá para conferir se o cabo virou o aparelho padrão: confira em Configurações > Som' }
        return
    }
    foreach ($atual in @(PadroesSvcl | Where-Object { $_.Id -match 'CABLE' })) {
        $volta = @(@($antes) | Where-Object { $_ -and $_.Direcao -eq $atual.Direcao -and $_.Papel -eq $atual.Papel -and $_.Id -notmatch 'CABLE' })
        if ($volta.Count) {
            Dizer "  o cabo virou o aparelho padrão ($($atual.Direcao), papel $($atual.Papel)): devolvendo o de antes"
            Start-Process -FilePath $Svcl -ArgumentList "/SetDefault `"$($volta[0].Id)`" $($volta[0].Papel)" -Wait -WindowStyle Hidden
        } else {
            Falhou "o cabo virtual está como aparelho padrão ($($atual.Direcao), papel $($atual.Papel)): escolha outro em Configurações > Som"
        }
    }
}

# A configuração da casa: casa.json; senão o config.json de antes (o primeiro comando o migra); senão o exemplo.
function LerConfig {
    foreach ($p in @($CasaArq, (Join-Path $CasaDir 'config.json'), (Join-Path $Raiz 'casa.exemplo.json'))) {
        if (Test-Path $p) { try { return (Get-Content $p -Raw -Encoding UTF8 | ConvertFrom-Json) } catch { } }
    }
    return $null
}
function CasaConfigurada { return ((Test-Path $CasaArq) -or (Test-Path (Join-Path $CasaDir 'config.json'))) }
function Portas {
    $c = LerConfig; $r = @()
    foreach ($k in @('porta_som', 'porta_dlna')) {
        if ($c -and $c.PSObject.Properties[$k]) { $r += [int]$c.$k }
    }
    if (-not $r.Count) { $r = @(8790, 8791) }
    return $r
}
function AppMusica {
    $c = LerConfig
    if ($c -and $c.PSObject.Properties['app_musica'] -and $c.app_musica -notmatch '^<') { return $c.app_musica }
    return 'Spotify.exe'
}

# Os programas que recebem as conexões da TV: o 'ligar' roda no python.exe (nunca no pythonw.exe: o firewall pode tratar os dois de jeito diferente). No .venv do
# Windows, o python.exe é um lançador que abre o python.exe real (sys._base_executable): o firewall vê os dois.
function ProgramasLigar([string]$base) {
    $r = @()
    if (Test-Path $Py) {
        $ErrorActionPreference = 'Continue'
        $o = & $Py -c "import os, sys; print(os.path.realpath(sys.executable)); print(os.path.realpath(getattr(sys, '_base_executable', sys.executable)))" 2>$null
        if ($LASTEXITCODE -eq 0) { $r += @($o | ForEach-Object { "$_".Trim() } | Where-Object { $_ }) }
    } else {
        $r += $Py   # ainda não existe (simulação ou venv por criar): o caminho que ele vai ter
        if ($base) { $r += $base }
    }
    $vistos = @{}; $fim = @()
    foreach ($x in $r) { $k = $x.ToLower(); if (-not $vistos.ContainsKey($k)) { $vistos[$k] = 1; $fim += $x } }
    return $fim
}
# Regra que BLOQUEIA um desses programas na entrada vence qualquer liberação: só avisa, não mexe no que não é nosso.
function BloqueiosDe([string[]]$programas) {
    $r = @()
    foreach ($p in $programas) {
        $fs = @(Get-NetFirewallApplicationFilter -Program $p -ErrorAction SilentlyContinue)
        foreach ($f in $fs) {
            $r += @($f | Get-NetFirewallRule -ErrorAction SilentlyContinue | Where-Object { "$($_.Action)" -eq 'Block' -and "$($_.Direction)" -eq 'Inbound' -and "$($_.Enabled)" -eq 'True' } | ForEach-Object { "$($_.DisplayName) ($p)" })
        }
    }
    return $r
}
# As regras criadas por este instalador (nomes guardados em instalado.json). A versão de antes marcava só $true.
function RegrasNossas {
    $e = LerEstado
    if (-not $e.ContainsKey('firewall')) { return @() }
    $v = $e['firewall']
    if ($v -is [bool]) { return @(Get-NetFirewallRule -Group 'Unissono' -ErrorAction SilentlyContinue | ForEach-Object { $_.Name }) }
    return @($v | Where-Object { $_ })
}

function DestinosSkill {
    $d = @(Join-Path $HOME '.pi\agent\skills\unissono')
    if (Test-Path (Join-Path $HOME '.claude')) { $d += (Join-Path $HOME '.claude\skills\unissono') }
    return $d
}
function SkillENossa([string]$pasta) {
    $f = Join-Path $pasta 'SKILL.md'
    return ((Test-Path $f) -and (Select-String -Path $f -Pattern '^name:\s*unissono\s*$' -Quiet))
}

# ------------------------------------------------------------------ instalar

function Instalar {
    Dizer ("Uníssono: instalando em $Raiz" + $(if ($Simular) { ' (simulação: nada muda)' } else { '' }))

    Passo '1/8 Python 3.12 ou mais novo'
    $base = $null
    if ((Test-Path $Py) -and (PythonServe $Py @())) { Dizer '  o .venv já tem um Python que serve' }
    else {
        $base = AcharPython
        if ($base) { Dizer "  achado: $base" }
        elseif (-not (TemWinget)) { Falhou 'sem Python 3.12+ e sem winget: instale o Python de https://www.python.org/downloads/ e rode de novo'; return }
        else {
            Fazer "instalando o Python pelo winget ($PythonWinget, só para este usuário)" {
                $rc = UsarWinget 'install' $PythonWinget
                AtualizarPath
                $script:base = AcharPython
                if ($script:base) { Marcar 'python' $PythonWinget } else { Falhou "o winget não deixou um Python que sirva (código $rc)" }
            }
            if (-not $Simular) { $base = $script:base; if (-not $base) { return } }
        }
    }

    Passo '2/8 ambiente .venv e o pacote (versões travadas)'
    if (Test-Path $Py) {
        if (-not (PythonServe $Py @())) { Falhou "o .venv tem um Python antigo (precisa de 3.12+): apague a pasta .venv e rode de novo"; return }
        Dizer '  .venv já existe'
    } else {
        Fazer "criando o .venv com $base" { $rc = Rodar $base @('-m', 'venv', $Venv); if ($rc -ne 0) { throw "venv falhou ($rc)" }; Marcar 'venv' $true }
    }
    Fazer 'instalando o pacote (pip install -c requirements.txt -e .)' {
        $rc = Rodar $Py @('-m', 'pip', 'install', '--disable-pip-version-check', '-q', '-c', (Join-Path $Raiz 'requirements.txt'), '-e', $Raiz)
        if ($rc -ne 0) { Falhou "pip install falhou (código $rc)" }
    }

    Passo '3/8 ffmpeg'
    if (Get-Command ffmpeg -ErrorAction SilentlyContinue) { Dizer '  ffmpeg já está no PATH' }
    elseif (-not (TemWinget)) { Falhou 'sem ffmpeg e sem winget: instale o ffmpeg (https://www.gyan.dev/ffmpeg/builds/) e ponha no PATH' }
    else {
        Fazer 'instalando o ffmpeg pelo winget (Gyan.FFmpeg)' {
            $rc = UsarWinget 'install' 'Gyan.FFmpeg'; AtualizarPath
            if (Get-Command ffmpeg -ErrorAction SilentlyContinue) { Marcar 'ffmpeg' 'Gyan.FFmpeg' }
            else { Falhou "o ffmpeg não apareceu no PATH (código $rc); abra um terminal novo e rode de novo" }
        }
    }

    Passo '4/8 svcl (NirSoft), com o SHA-256 conferido'
    $shaSvcl = Join-Path $Ferr 'svcl.sha256'
    $hZip = HashEsperado $shaSvcl 'svcl-x64.zip'; $hExe = HashEsperado $shaSvcl 'svcl.exe'
    if (-not $hZip -or -not $hExe) { Falhou 'ferramentas\svcl.sha256 sem os hashes: o svcl não é baixado sem conferir' }
    elseif (HashConfere $Svcl $hExe) { Dizer '  svcl.exe já está em ferramentas\ e o hash confere' }
    else {
        Fazer "baixando $UrlSvcl e conferindo o SHA-256" {
            $tmp = Join-Path $env:TEMP ('unissono-svcl-' + [guid]::NewGuid().ToString('N'))
            New-Item -ItemType Directory -Force -Path $tmp | Out-Null
            try {
                $zip = Join-Path $tmp 'svcl-x64.zip'
                Baixar $UrlSvcl $zip
                if (-not (HashConfere $zip $hZip)) {
                    Falhou 'o svcl baixado não confere com ferramentas\svcl.sha256 (versão nova da NirSoft?). Não foi usado. Confira à parte e atualize o hash.'
                } else {
                    Expand-Archive -Path $zip -DestinationPath $tmp -Force
                    if (-not (HashConfere (Join-Path $tmp 'svcl.exe') $hExe)) { Falhou 'o svcl.exe de dentro do zip não confere. Não foi usado.' }
                    else {
                        New-Item -ItemType Directory -Force -Path $Ferr | Out-Null
                        Copy-Item (Join-Path $tmp 'svcl.exe') $Svcl -Force
                        Marcar 'svcl' $true
                        Dizer '  svcl.exe conferido e posto em ferramentas\'
                    }
                }
            } finally { Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue }
        }
    }

    Passo '5/8 cabo virtual (VB-CABLE), só com o seu consentimento'
    if (CaboPresente) {
        Dizer '  o cabo virtual já está instalado'
        $e = LerEstado
        if (-not $Simular) { DevolverPadroes $(if ($e.ContainsKey('padroes_antes')) { $e['padroes_antes'] } else { $null }) }
    }
    elseif ($SemCaboVirtual) { Dizer '  pulado (-SemCaboVirtual): a origem será uma saída que ninguém ouve' }
    else {
        Dizer '  O cabo virtual é a origem recomendada: o app de música toca nele, ninguém o ouve, e o Uníssono'
        Dizer '  manda o som aos aparelhos. É o VB-CABLE, da VB-Audio (gratuito; doação voluntária), baixado do site oficial.'
        Dizer '  Pede permissão de administrador e às vezes reiniciar o PC. Ele nunca vira o aparelho padrão do Windows.'
        Dizer '  Sem ele, o configurar usa uma saída que ninguém ouve (um dongle ou fone USB sem nada ligado).'
        $sim = $false
        if ($CaboVirtual) { $sim = $true; Dizer '  consentimento dado com -CaboVirtual' }
        elseif ($SemPerguntas) { Dizer '  -SemPerguntas sem -CaboVirtual: o cabo não é instalado' }
        else { $sim = Perguntar 'Instalar o cabo virtual agora?' $false }
        if ($sim -and -not $Simular -and -not (SvclOk)) {
            Falhou 'o cabo virtual só entra com o svcl conferido (é ele que devolve o aparelho padrão se o Windows trocar); veja o passo 4'
            $sim = $false
        }
        if ($sim) {
            Fazer "baixando $UrlCabo, conferindo o SHA-256 e a assinatura, e instalando como administrador" {
                $hCabo = HashEsperado (Join-Path $Ferr 'vbcable.sha256') ([IO.Path]::GetFileName($UrlCabo))
                $pasta = Join-Path $Ferr 'vbcable'
                $zip = Join-Path $env:TEMP ('unissono-' + [IO.Path]::GetFileName($UrlCabo))
                Baixar $UrlCabo $zip
                if (-not (HashConfere $zip $hCabo)) { Falhou 'o pacote do cabo virtual não confere com ferramentas\vbcable.sha256. Não foi usado.'; return }
                New-Item -ItemType Directory -Force -Path $pasta | Out-Null
                Expand-Archive -Path $zip -DestinationPath $pasta -Force
                Remove-Item $zip -ErrorAction SilentlyContinue
                $setup = Join-Path $pasta 'VBCABLE_Setup_x64.exe'
                $sig = Get-AuthenticodeSignature $setup
                if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch $AssinaturaCabo) {
                    Falhou "a assinatura do instalador do cabo não é a esperada ($($sig.Status)). Não foi usado."; return
                }
                $antes = @(PadroesSvcl)
                Marcar 'padroes_antes' $antes   # guardado: se o cabo só aparecer depois do reinício, a próxima rodada devolve
                Dizer '  (o Windows vai pedir permissão de administrador para o driver do cabo)'
                try {
                    $p = Start-Process -FilePath $setup -ArgumentList '-i', '-h' -Verb RunAs -Wait -PassThru
                    Dizer "  instalador do cabo terminou (código $($p.ExitCode))"
                } catch { Falhou "o instalador do cabo não rodou: $($_.Exception.Message)"; return }
                Start-Sleep -Seconds 3
                DevolverPadroes $antes
                Marcar 'vbcable' $true
                if (CaboPresente) { Dizer '  cabo virtual instalado' }
                else { Dizer '  o cabo ainda não aparece: reinicie o PC e rode este instalador de novo (ele continua daqui)' }
            }
        }
    }

    Passo '6/8 firewall (só rede privada, só o programa que roda o ligar)'
    $portas = Portas
    $progs = @(ProgramasLigar $base)
    Dizer "  programas: $($progs -join '; ')"
    $esperado = @()   # nome, programa, protocolo, portas
    for ($i = 0; $i -lt $progs.Count; $i++) {
        $esperado += [pscustomobject]@{ Nome = "Unissono-TCP-$($i + 1)"; Programa = $progs[$i]; Proto = 'TCP'; Portas = (@($portas | Sort-Object) -join ',') }
        $esperado += [pscustomobject]@{ Nome = "Unissono-SSDP-$($i + 1)"; Programa = $progs[$i]; Proto = 'UDP'; Portas = '1900' }
    }
    $ok = $true
    if (-not $progs.Count) { Falhou 'não achei o python.exe do .venv para a regra do firewall: rode o instalador de novo'; $ok = $false; $esperado = @() }
    foreach ($x in $esperado) {
        $regra = Get-NetFirewallRule -Name $x.Nome -ErrorAction SilentlyContinue
        if (-not $regra) { $ok = $false; break }
        $prog = "$(($regra | Get-NetFirewallApplicationFilter).Program)"
        $pf = $regra | Get-NetFirewallPortFilter
        $tem = (@("$($pf.LocalPort)" -split '[,\s]+' | Where-Object { $_ -match '^\d+$' } | ForEach-Object { [int]$_ }) | Sort-Object) -join ','
        if ($prog -ne $x.Programa -or "$($pf.Protocol)" -ne $x.Proto -or $tem -ne $x.Portas -or "$($regra.Profile)" -ne 'Private' -or "$($regra.Action)" -ne 'Allow') { $ok = $false; break }
    }
    if (-not $esperado.Count) { }
    elseif ($ok) { Dizer "  regras já existem (TCP $($portas -join ', ') e UDP 1900, rede privada, para $($progs.Count) programa(s))" }
    else {
        $velhas = @(RegrasNossas)   # só as que este instalador criou antes
        $linhas = @()
        foreach ($n in $velhas) { $linhas += "Remove-NetFirewallRule -Name '$n' -ErrorAction SilentlyContinue" }
        foreach ($x in $esperado) {
            $desc = if ($x.Proto -eq 'TCP') { 'Unissono: som e servidor de midia para a TV (TCP)' } else { 'Unissono: a TV acha o servidor de midia (SSDP, UDP 1900)' }
            $linhas += "New-NetFirewallRule -Name '$($x.Nome)' -DisplayName '$desc' -Group 'Unissono' -Direction Inbound -Action Allow -Program '$($x.Programa -replace "'", "''")' -Protocol $($x.Proto) -LocalPort $($x.Portas) -Profile Private | Out-Null"
        }
        $codigo = $linhas -join "`r`n"
        if ($Simular) { foreach ($l in $linhas) { Dizer "  [simular]   $l" } }
        Fazer "criando as regras: TCP $($portas -join ', ') e UDP 1900, só na rede privada, para o python.exe do ligar (administrador)" {
            $rc = ComoAdmin 'regra do firewall' $codigo
            $criadas = @($esperado | Where-Object { Get-NetFirewallRule -Name $_.Nome -ErrorAction SilentlyContinue } | ForEach-Object { $_.Nome })
            if ($rc -eq 0 -and $criadas.Count -eq $esperado.Count) { Marcar 'firewall' $criadas }
            else {
                if ($criadas.Count) { Marcar 'firewall' $criadas }
                Falhou 'regra do firewall não criada (administrador recusado? já existe outra regra com o mesmo nome?)'
            }
        }
    }
    $bloq = @(BloqueiosDe $progs)
    if ($bloq.Count) { Dizer "  atenção: regra(s) do Windows BLOQUEIAM o programa do ligar e vencem a liberação: $($bloq -join '; '). Apague-as em Segurança do Windows > Firewall > Configurações avançadas (ver docs\PROBLEMAS-COMUNS.md)" }
    $publicas = @(Get-NetConnectionProfile -ErrorAction SilentlyContinue | Where-Object { "$($_.NetworkCategory)" -eq 'Public' })
    if ($publicas.Count) { Dizer "  atenção: há rede como Pública ($($publicas.Count)), e a regra do Uníssono vale só na rede privada. Não mudei o perfil: se é a rede da sua casa e a TV não achar o PC, marque como Privada (Configurações > Rede e Internet > a rede > Propriedades > Tipo de perfil de rede)" }

    Passo '7/8 skill do agente'
    $copiadas = @()
    foreach ($d in @(DestinosSkill)) {
        if ((Test-Path $d) -and -not (SkillENossa $d)) { Falhou "$d existe e não é a skill do Uníssono: não mexi"; continue }
        Fazer "copiando skill\ para $d" {
            New-Item -ItemType Directory -Force -Path $d | Out-Null
            Copy-Item -Path (Join-Path $Raiz 'skill\*') -Destination $d -Recurse -Force
        }
        $copiadas += $d
    }
    if ($copiadas.Count) { Marcar 'skills' $copiadas }

    Passo '8/8 autoteste'
    # Com a casa configurada, o verificar inteiro; antes do configurar, o verificar reprovaria só por falta do casa.json:
    # aí o autoteste confere as importações, o comando, o ffmpeg e o svcl.
    $comVerificar = (Test-Path (Join-Path $Raiz 'som\verificar.py')) -and (CasaConfigurada)
    if ($Simular) {
        if ($comVerificar) { Dizer '  [simular] unissono verificar' }
        else { Dizer '  [simular] importações do pacote, o comando unissono, ffmpeg e svcl (o verificar vem depois do configurar)' }
    } elseif ($comVerificar) {
        $rc = Rodar $Comando @('verificar'); if ($rc -ne 0) { Falhou "unissono verificar saiu com $rc" }
    } else {
        $rc = Rodar $Py @('-c', "import numpy, soundcard, som.cli, som.configurar, som.comum, som.eq, som.dlna, som.roku, som.servidor, som.verificar, som.provar; print('  importações ok')")
        if ($rc -ne 0) { Falhou 'as importações do pacote falharam' }
        if (-not (Test-Path $Comando)) { Falhou 'o comando unissono não foi criado no .venv' }
        if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { Falhou 'ffmpeg fora do PATH' }
        if (-not (HashConfere $Svcl $hExe)) { Falhou 'svcl ausente ou com hash diferente' }
    }

    Dizer ''
    if (-not (CasaConfigurada)) {
        Dizer "Próximo passo: & '$Comando' configurar   (até 3 perguntas; descobre a TV, as saídas e o microfone)"
    }
    Dizer "Depois: & '$Comando' iniciar   (liga em segundo plano) e, com a música tocando,   & '$Comando' calibrar"
}

# ------------------------------------------------------------------ desinstalar

function Desinstalar {
    Dizer ("Uníssono: desinstalando de $Raiz" + $(if ($Simular) { ' (simulação: nada muda)' } else { '' }))
    $estado = LerEstado

    Passo '1/6 parar e devolver o app de música ao aparelho padrão'
    if ((Test-Path $Py) -and (CasaConfigurada) -and (Test-Path (Join-Path $CasaDir 'eq.json'))) {
        Fazer 'unissono desligar (para o ligar, tira os mudos)' { [void](Rodar $Py @('-m', 'som', 'desligar')) }
    }
    $app = AppMusica
    $sv = $null
    if (SvclOk) { $sv = $Svcl }
    else {   # a casa pode usar um svcl de outra pasta (campo "svcl" do casa.json): só com o mesmo hash
        $c = LerConfig
        if ($c -and $c.PSObject.Properties['svcl'] -and $c.svcl -notmatch '^<' -and (Test-Path $c.svcl)) {
            if (HashConfere $c.svcl $HashSvclExe) { $sv = $c.svcl } else { Dizer "  o svcl do casa.json não confere com ferramentas\svcl.sha256: não usei" }
        }
    }
    if ($sv) {
        Fazer "svcl /SetAppDefault DefaultRenderDevice all $app" {
            Start-Process -FilePath $sv -ArgumentList "/SetAppDefault DefaultRenderDevice all `"$app`"" -Wait -WindowStyle Hidden
        }
    } else { Dizer "  sem o svcl: confira em Configurações > Som > Mixer de volume se o $app está no aparelho padrão" }

    Passo '2/6 firewall (só as regras que este instalador criou)'
    $nossas = @(RegrasNossas | Where-Object { Get-NetFirewallRule -Name $_ -ErrorAction SilentlyContinue })
    if ($nossas.Count) {
        Fazer "tirando as regras $($nossas -join ', ') (administrador)" {
            $rc = ComoAdmin 'tirar a regra do firewall' (($nossas | ForEach-Object { "Remove-NetFirewallRule -Name '$_'" }) -join "`r`n")
            $sobra = @($nossas | Where-Object { Get-NetFirewallRule -Name $_ -ErrorAction SilentlyContinue })
            if ($rc -ne 0 -or $sobra.Count) { Marcar 'firewall' $sobra; Falhou 'regras do firewall não tiradas' } else { Marcar 'firewall' $null }
        }
    } else { Dizer '  nenhuma regra criada por este instalador' }

    Passo '3/6 skill do agente (só as cópias que este instalador pôs)'
    $postas = @(if ($estado.ContainsKey('skills')) { @($estado['skills']) | Where-Object { $_ } })
    foreach ($d in @(DestinosSkill)) {
        if (-not (SkillENossa $d)) { continue }
        if ($postas -contains $d) { Fazer "apagando $d" { Remove-Item $d -Recurse -Force } }
        else { Dizer "  $d não foi posta por este instalador: fica" }
    }
    if ($postas.Count) { Marcar 'skills' $null }

    Passo '4/6 cabo virtual'
    $temCabo = $estado.ContainsKey('vbcable') -and (Test-Path (Join-Path $Ferr 'vbcable\VBCABLE_Setup_x64.exe'))
    if (-not $temCabo) { Dizer '  este instalador não pôs o cabo virtual: fica como está' }
    elseif (Perguntar 'Tirar o cabo virtual (pede administrador; pode pedir reinício)?' $true) {
        Fazer 'desinstalando o VB-CABLE (administrador)' {
            $antes = PadroesSvcl
            try {
                $p = Start-Process -FilePath (Join-Path $Ferr 'vbcable\VBCABLE_Setup_x64.exe') -ArgumentList '-u', '-h' -Verb RunAs -Wait -PassThru
                Dizer "  desinstalador do cabo terminou (código $($p.ExitCode)); talvez peça reinício"
                Marcar 'vbcable' $null
            } catch { Falhou "o desinstalador do cabo não rodou: $($_.Exception.Message)" }
            DevolverPadroes ($antes | Where-Object { $_.Id -notmatch 'CABLE' })
        }
    }

    Passo '5/6 ffmpeg, Python e o .venv'
    if ($estado.ContainsKey('ffmpeg') -and (Perguntar 'Tirar o ffmpeg que este instalador pôs?' $true)) {
        Fazer 'winget uninstall Gyan.FFmpeg' { [void](UsarWinget 'uninstall' 'Gyan.FFmpeg'); Marcar 'ffmpeg' $null }
    }
    if ($estado.ContainsKey('python')) {
        if (Perguntar "Tirar também o Python ($($estado['python'])) que este instalador pôs? Outros programas podem usá-lo" $false) {
            Fazer "winget uninstall $($estado['python'])" { [void](UsarWinget 'uninstall' $estado['python']); Marcar 'python' $null }
        } else { Dizer "  o Python fica (para tirar depois: winget uninstall $($estado['python']))" }
    }
    if (Test-Path $Venv) {
        if ($estado.ContainsKey('venv') -or (Perguntar 'O .venv não foi criado por este instalador. Apagar mesmo assim?' $false)) {
            Fazer 'apagando o .venv' { Remove-Item $Venv -Recurse -Force }
        } else { Dizer '  o .venv fica' }
    }

    Passo '6/6 ferramentas e a configuração da casa'
    # Só o que este instalador pôs; o instalador do cabo e o registro ficam enquanto o cabo não tiver saído.
    $resto = LerEstado
    if ($estado.ContainsKey('svcl') -and (Test-Path $Svcl)) { Fazer "apagando $Svcl" { Remove-Item $Svcl -Force } }
    $pastaCabo = Join-Path $Ferr 'vbcable'
    if ((Test-Path $pastaCabo) -and -not $resto.ContainsKey('vbcable')) { Fazer "apagando $pastaCabo" { Remove-Item $pastaCabo -Recurse -Force } }
    if (Test-Path $EstadoArq) {
        if ($Falhas.Count -eq 0 -and -not $resto.ContainsKey('vbcable')) { Fazer "apagando $EstadoArq" { Remove-Item $EstadoArq -Force } }
        else { Dizer '  o registro do que foi instalado fica (algo não saiu): rode -Desinstalar de novo depois' }
    }
    $nomesCasa = @('casa.json', 'casa.json.bak', 'casa.json.anterior', 'estado.json', 'estado.json.bak', 'eq.json', 'eq.json.bak',
                   'eq.json.anterior', 'config.json', 'config.json.migrado', 'eq-tipos.local.json', 'local', 'registro')
    $casa = @($nomesCasa | ForEach-Object { Join-Path $CasaDir $_ } | Where-Object { Test-Path $_ })
    if (-not $casa.Count) { Dizer '  sem configuração da casa' }
    elseif ($SemPerguntas -or $Simular) {
        Dizer ('  a configuração da casa fica (só sai com a sua palavra): ' + (($casa | ForEach-Object { Split-Path $_ -Leaf }) -join ', '))
    } elseif (Perguntar ('Apagar também a configuração desta casa (' + (($casa | ForEach-Object { Split-Path $_ -Leaf }) -join ', ') + ')? Não tem volta') $false) {
        foreach ($x in $casa) { Remove-Item $x -Recurse -Force; Dizer "  apagado $x" }
    } else { Dizer '  a configuração da casa fica' }
}

# ------------------------------------------------------------------ principal

try {
    if ($Desinstalar) { Desinstalar } else { Instalar }
} catch {
    Falhou $_.Exception.Message
}
Dizer ''
if ($Falhas.Count) {
    Dizer "Terminou com $($Falhas.Count) falha(s):"
    foreach ($f in $Falhas) { Dizer "  - $f" }
    Dizer 'Veja docs\PROBLEMAS-COMUNS.md e rode de novo (o que já está pronto fica).'
    exit 1
}
Dizer $(if ($Simular) { 'Simulação terminada: nada mudou.' } elseif ($Desinstalar) { 'Desinstalado.' } else { 'Instalado. Autoteste verde.' })
exit 0
