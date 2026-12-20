# Como contribuir com o CapturaURL

Para propor uma mudança, crie uma branch a partir de `main` e abra um pull request. Descreva o problema, o resultado esperado e os testes executados. Para mudanças visuais, inclua capturas sem caminhos pessoais, histórico ou links privados.

## Compilar e testar

Com Python 3.13 x64, PowerShell e Inno Setup 6 no Windows, execute na raiz do repositório.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --no-deps --require-hashes -r packaging/requirements.txt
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

A publicação oficial é feita por mantenedores com permissão para enviar tags ao repositório. Uma alteração na documentação não exige nova versão.

A versão 1.0 usa a tag v1.0.0. As tags v1.1.1 e v1.1.2 pertencem à numeração antiga. A partir de 1.2.0, use sempre uma versão superior à última publicada. Antes de publicar, a automação instala a 1.2.0 em um Windows temporário, executa o instalador novo e verifica os motores, a pasta de dados, o PATH, o atalho e a abertura do aplicativo.

1. Revise as mudanças e atualize [baixador/VERSION](baixador/VERSION) no formato `X.Y.Z`, sem o prefixo `v`.
2. Com a alteração integrada à branch `main`, sincronize a cópia local e execute os testes e a compilação acima. Confira o instalador antes de prosseguir.
3. No commit testado, crie e envie a tag correspondente. Os comandos abaixo pressupõem que `origin` aponta para o repositório oficial.

```powershell
$version = (Get-Content baixador/VERSION -Raw).Trim()
if ($version -eq '1.0') { $version = '1.0.0' }
if ($version -notmatch '^\d+\.\d+\.\d+$') { throw 'Versão inválida' }
git tag -a "v$version" -m "CapturaURL $version"
if ($LASTEXITCODE -ne 0) { throw 'Falha ao criar a tag' }
git push origin "refs/tags/v$version"
```

4. Acompanhe a [automação de publicação](.github/workflows/release.yml) no [GitHub Actions](https://github.com/PedrinhoRDO/CapturaURL/actions). Ela confere a versão, compila o instalador e publica a versão estável com `CapturaURL-Setup.exe` e `SHA256.txt`.
5. Confira os arquivos na [página de versões](https://github.com/PedrinhoRDO/CapturaURL/releases). Em uma instalação anterior, teste a detecção em **Configurações → Avançado** e confirme que as preferências e o histórico permanecem após a atualização.

O [atualizador](baixador/updates.py) consulta a API pública do GitHub ao abrir a versão instalada. Ele compara a versão, a origem do instalador e o SHA-256 informado pela API. Essa verificação depende da integridade da conta e do GitHub.

## Terminal e automação

Abra um terminal novo. Caso o terminal ainda não tenha recebido o PATH, execute `& "$env:LOCALAPPDATA\Programs\CapturaURL\bin\capturaurl.exe" schema` no PowerShell.

```powershell
capturaurl schema
capturaurl doctor
capturaurl inspect --url "https://example.org/video.mp4"
capturaurl fetch --url "https://example.org/video.mp4" --formato mp3 --qualidade 192 --privacidade clean
```

Os endereços acima são ilustrativos. Leia uma linha JSON UTF-8 por evento e confira o código de saída. Zero indica sucesso e 2 indica erro tratado. Para agentes, prefira `fetch`, com destino absoluto, sem sobrescrita e com as fontes configuradas na janela. Opções de privacidade disponíveis são clean, shuffle, strip e keep. Para vídeo use best, 1080p, 720p, 480p ou 360p. Para áudio use 128, 192 ou 320. A CLI clássica conserva download, inspect-profile e download-profile com opções próprias. Não forneça credenciais nem links privados a agentes. Saídas de inspeção e logs da CLI clássica podem conter a URL informada.

### Perfis e stories pelo terminal

Use `--aba` com `inspect-profile` ou `download-profile` para escolher `videos`, `posts`, `destaques` ou `stories`. A CLI só consulta a sessão quando o navegador é indicado explicitamente. Use somente links autorizados. Não publique URLs privadas, cookies ou a saída bruta do terminal.

Com o aplicativo instalado, informe um perfil real na variável $perfil. Para testar o acesso público, omita a opção de navegador.

```powershell
$perfil = Read-Host "Link do perfil autorizado"
capturaurl inspect-profile --url "$perfil" --aba stories --cookies firefox
capturaurl download-profile --url "$perfil" --aba stories --cookies firefox --sem-imagens --limite 1
.\.venv\Scripts\python.exe tests/perfil_real.py --cli "$env:LOCALAPPDATA\Programs\CapturaURL\bin\capturaurl.exe" --url "$perfil" --aba stories --navegador firefox
```

O teste manual usa uma pasta temporária, exige um MP4 com vídeo e duração positiva e verifica a decodificação até o fim. Escolha um perfil com vídeo ativo na aba solicitada. A saída informa duração, tamanho e presença de áudio.

## Verificações automáticas

Ao abrir uma proposta de alteração para a main, confira os resultados do CodeQL e dos testes no Windows. A automação de testes valida os hashes, executa a suíte e compila o instalador sem publicá-lo. A publicação continua separada e depende de uma tag de versão.

O Dependabot verifica semanalmente as ações do GitHub e os dois arquivos de dependências Python. Revise as propostas antes de integrar. Mantenha as versões diretas de requirements.txt sincronizadas com packaging/requirements.txt, que inclui as dependências transitivas e seus hashes para Windows x64. Confira também o Python incorporado e o pip em packaging/build.ps1, que ficam fora desses manifestos.
