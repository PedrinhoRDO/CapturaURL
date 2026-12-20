# CapturaURL

Aplicativo para Windows x64 que baixa mídia autorizada e converte para MP4, MP3 ou M4A. A interface e a linha de comando usam Python, Qt WebEngine, yt-dlp, gallery-dl, FFmpeg e FFprobe.

## Instalar

Baixe [CapturaURL-Setup.exe](https://github.com/PedrinhoRDO/CapturaURL/releases/latest/download/CapturaURL-Setup.exe). Execute o arquivo e mantenha a conexão com a internet. O instalador inclui Python e baixa as dependências de versões fixas, verificadas por SHA-256. Reserve cerca de 4 GB livres durante a instalação. Não exige administrador. O executável não possui assinatura Authenticode.

Procure **CapturaURL** no menu Iniciar. Para remover, use Aplicativos instalados no Windows. O aplicativo grava preferências e histórico em `%LOCALAPPDATA%\CapturaURL\dados` e sugere a pasta Downloads do usuário. A desinstalação preserva esses dados e a mídia.

## Usar

Cole uma URL pública em Baixar vídeo, verifique os dados, escolha nome, pasta, formato e privacidade. Baixar agora prioriza o item na fila. As fontes opcionais ficam em Configurações → Fontes e sites. Um cadastro de domínio não cria um extrator. Suporte e acesso variam por fonte. Alguns extratores precisam do Node.js no PATH.

Os modos de privacidade alteram tags editáveis. Não garantem anonimato. Arquivos ainda podem conter informações técnicas e o histórico local registra nomes e caminhos. A opção Sobrescrever substitui o destino após validação. Ao fechar durante uma transferência, confirme a interrupção e verifique novamente o link para recomeçar.

## Terminal e agentes

Abra um terminal novo. Caso o terminal ainda não tenha recebido o PATH, execute `& "$env:LOCALAPPDATA\Programs\CapturaURL\bin\capturaurl.exe" schema` no PowerShell.

```powershell
capturaurl schema
capturaurl doctor
capturaurl inspect --url "https://example.org/video.mp4"
capturaurl fetch --url "https://example.org/video.mp4" --formato mp3 --qualidade 192 --privacidade clean
```

Os endereços acima são ilustrativos. Leia uma linha JSON UTF-8 por evento e confira o código de saída. Zero indica sucesso e 2 indica erro tratado. Para agentes, prefira `fetch`, com destino absoluto, sem sobrescrita e com as fontes configuradas na janela. Opções de privacidade disponíveis são clean, shuffle, strip e keep. Para vídeo use best, 1080p, 720p, 480p ou 360p. Para áudio use 128, 192 ou 320. A CLI clássica conserva download, inspect-profile e download-profile com opções próprias. Não forneça credenciais nem links privados a agentes. Saídas de inspeção e logs da CLI clássica podem conter a URL informada.

## Compilar e testar

Com Python 3.13 x64, PowerShell e Inno Setup 6 no Windows, execute na raiz do repositório.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --no-deps --require-hashes -r packaging/windows.lock
New-Item -ItemType Directory -Force work
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe tests/window.py
$env:QT_SCALE_FACTOR='1.25'
.\.venv\Scripts\python.exe tests/scale.py
Remove-Item Env:QT_SCALE_FACTOR
.\.venv\Scripts\python.exe baixador/desktop.py
.\packaging\build.ps1
```

A automação abre janelas, usa mídia gerada localmente e serve apenas em loopback. O teste de pasta sem permissão modifica temporariamente a ACL de uma pasta descartável. A saída do build fica em work/release.

## Publicar uma atualização

Após revisar e testar as mudanças na branch main, incremente baixador/VERSION no formato X.Y.Z e envie uma tag vX.Y.Z correspondente. A automação de publicação compila o instalador e cria a versão estável. A janela instalada consulta a API pública do GitHub na abertura e oferece a mesma consulta em Configurações → Avançado. A instalação só começa com confirmação e fila vazia. A origem do instalador e seu SHA-256 são conferidos contra os metadados da release. Essa verificação depende da integridade da conta e do GitHub.

## Licença

Código do CapturaURL sob GPL-3.0-or-later. O Python incorporado mantém a licença da Python Software Foundation. Pacotes de terceiros são obtidos separadamente pelo instalador e mantêm suas próprias licenças.
