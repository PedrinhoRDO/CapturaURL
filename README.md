<p align="center">
  <img src="baixador/logo.svg" alt="Logo do CapturaURL" width="92" height="92">
</p>

<h1 align="center">CapturaURL</h1>

Salve vídeos em **MP4** ou extraia o áudio em **MP3** ou **M4A** no Windows. Escolha a qualidade, a pasta de destino e quais metadados manter em cada arquivo.

**[Baixar o instalador para Windows x64](https://github.com/PedrinhoRDO/CapturaURL/releases/latest/download/CapturaURL-Setup.exe)** · [Instalar pelo PowerShell](#instalar-pelo-powershell) · [Ver versões e novidades](https://github.com/PedrinhoRDO/CapturaURL/releases)

O [código do aplicativo](baixador/), os [arquivos de instalação](packaging/) e os [testes](tests/) são públicos. Para conferir o código de uma versão específica, abra a publicação correspondente e baixe **Source code (zip)**. Para instalar o aplicativo pronto, escolha **CapturaURL-Setup.exe**.

## Conheça o aplicativo

Confira a prévia da mídia e escolha o formato, a qualidade e a pasta antes de baixar.

![Tela de download com prévia de um vídeo sobre fractais e as opções de privacidade](docs/images/video.png)

| Seleção de coleções | Histórico de downloads | Preferências |
|:---:|:---:|:---:|
| [![Perfil com filtros de conteúdo e datas](docs/images/perfil.png)](docs/images/perfil.png) | [![Histórico com arquivos em MP4, MP3 e M4A](docs/images/historico.png)](docs/images/historico.png) | [![Configurações do tema e das animações](docs/images/preferencias.png)](docs/images/preferencias.png) |

*Clique nas miniaturas para ampliar. As capturas mostram o aplicativo em execução com mídia e dados de demonstração.*

## Instalação

**Já tem o CapturaURL?** Você pode atualizar a instalação existente sem desinstalar o aplicativo. Abra **Configurações → Avançado → Verificar atualizações** e confirme a instalação com a fila vazia.

1. Reserve cerca de **4 GB livres** e mantenha a conexão com a internet durante a instalação.
2. Execute `CapturaURL-Setup.exe`. O instalador inclui Python e baixa os componentes necessários. Você pode instalar sem privilégios de administrador.
3. Abra o menu **Iniciar**, procure **CapturaURL** e abra o aplicativo.

> O instalador ainda não possui assinatura digital Authenticode. Baixe-o pela página oficial de versões. O arquivo `SHA256.txt` está disponível na mesma página para conferir a integridade do download.

### Instalar pelo PowerShell

Feche o CapturaURL, abra o PowerShell como usuário comum, cole o bloco inteiro e pressione Enter. O comando baixa a última versão estável, compara o SHA-256 com o valor publicado pelo GitHub e abre o assistente de instalação. Siga as instruções na tela.

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $repo = 'PedrinhoRDO/CapturaURL'
    $release = Invoke-RestMethod "https://api.github.com/repos/$repo/releases/latest"
    $tag = $release.tag_name
    $nome = 'CapturaURL-Setup.exe'
    $url = "https://github.com/$repo/releases/download/$tag/$nome"
    $item = @($release.assets | Where-Object browser_download_url -eq $url)
    if ($tag -notmatch '^v\d+\.\d+\.\d+$' -or $item.Count -ne 1 -or
        $item[0].digest -notmatch '^sha256:[a-f0-9]{64}$') {
        throw 'Versão ou verificação do instalador indisponível.'
    }
    $pasta = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
    $exe = Join-Path $pasta.FullName $nome
    Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $exe
    if ("sha256:$((Get-FileHash $exe -Algorithm SHA256).Hash)" -ne $item[0].digest) {
        throw 'SHA-256 divergente. Instalação interrompida.'
    }
    Start-Process -FilePath $exe -Wait
}
```

Essa conferência detecta diferenças entre o arquivo e a publicação. Ela depende da integridade da conta do projeto e do GitHub. Depois de instalar, abra **um novo PowerShell** e execute `capturaurl doctor` para conferir a versão e os componentes.

## Seu primeiro download

1. Em **Vídeos e posts**, cole um link público de mídia que você tem autorização para baixar e clique em **Verificar**.
2. Confira o título e o autor. Ajuste o nome do arquivo e a pasta de destino.
3. Escolha o formato, a qualidade e o modo de privacidade.
4. Clique em **Baixar agora** para dar prioridade ao item ou em **Adicionar à fila** para colocá-lo no fim da lista. A transferência começa assim que houver uma vaga.

| Para salvar | Formato | Qualidade disponível |
|---|---|---|
| Vídeo | MP4 | Melhor disponível, 1080p, 720p, 480p ou 360p |
| Áudio | MP3 ou M4A | 128, 192 ou 320 kbps |

A resolução depende da mídia original. Por padrão, se o nome já existir, o aplicativo cria uma cópia numerada.

## Organize seus downloads

- **Perfil** permite selecionar vídeos, posts, destaques ou stories quando a fonte oferece esses conteúdos. Use os filtros de data, quantidade e tipo de mídia para limitar a seleção.
- **Fila** mostra o progresso das transferências. Você pode cancelar uma tarefa, remover um item pendente ou repetir um download que falhou.
- **Histórico** permite buscar por título ou autor, abrir a pasta e localizar um arquivo que mudou de lugar.

### Instagram e stories

1. Em **Configurações → Geral → Navegador do Instagram**, escolha o navegador em que você usa a conta. Use **Abrir Instagram** para entrar pelo próprio navegador e clique em **Salvar alterações** no CapturaURL.
2. Em **Perfil**, cole o link do perfil. Escolha **Posts** para reunir fotos, vídeos e Reels ou **Stories** para ver os itens ativos. Também é possível colar um link direto de story.
3. Em **Conteúdo**, filtre por fotos e vídeos, só fotos ou só vídeos. Clique em **Selecionar por capa**, marque os itens desejados e confirme em **Usar seleção**. O limite é aplicado depois da seleção. Confira o total antes de clicar em **Adicionar à fila**.

Ao verificar um perfil do Instagram, o aplicativo consulta Posts, Destaques e Stories em paralelo. Você pode alternar entre as abas sem repetir a consulta. A seleção por capa e os filtros ficam guardados em cada aba. Clique em **Verificar** para atualizar. Trocar de perfil ou de sessão inicia outra verificação.

O acesso público pode mostrar apenas uma prévia. A configuração guarda o nome do navegador. O extrator consulta os cookies do Instagram no navegador escolhido para listar o conteúdo ao qual sua conta tem acesso. Para voltar ao modo sem sessão, selecione **Público** e salve. Se a sessão expirar, entre novamente pelo navegador e repita a consulta. A disponibilidade depende das permissões da conta e da fonte.

## Fontes e privacidade

YouTube, Instagram, TikTok, Vimeo e Loom vêm ativados por padrão. Para habilitar outras fontes, abra **Configurações → Fontes e sites**, pesquise pelo nome ou domínio, ative a opção desejada e clique em **Salvar alterações**. Os botões **Salvar alterações** e **Cancelar** aparecem apenas quando há mudanças pendentes.

A disponibilidade varia conforme o site e as permissões de acesso. Cadastrar um domínio por si só não garante que o aplicativo consiga extrair a mídia.

**Apagar metadados** remove os campos descritivos e verifica o resultado antes de salvar. **Metadados aleatórios** gera um nome de arquivo e valores novos para campos como título, autor e data. **Remover apenas rastreio e origem** preserva o título básico. **Manter metadados originais** conserva os campos compatíveis com o formato de saída.

Essas opções afetam o arquivo. Dados técnicos de reprodução, conteúdo visível e audível, registros da plataforma e histórico local podem identificar a origem ou a atividade. Nenhum modo garante anonimato.

## Dúvidas frequentes

### Como atualizo o aplicativo?

A versão instalada procura atualizações ao iniciar. Para consultar manualmente, abra **Configurações → Avançado → Verificar atualizações**. Antes de confirmar a instalação, esvazie a fila e salve ou cancele as alterações pendentes.

### O que faço se um download falhar?

Confira se o link está acessível e se a fonte está ativada. Em **Configurações → Avançado**, verifique o estado dos componentes. Se você fechou o aplicativo durante uma transferência, verifique o link novamente para recomeçar.

### Onde ficam meus dados?

O destino sugerido é `Downloads\CapturaURL`. As preferências e o histórico ficam em `%LOCALAPPDATA%\CapturaURL\dados`. A remoção por **Aplicativos instalados** do Windows preserva esses dados e os arquivos baixados.

## Ajuda e contribuição

[Relatar um problema](https://github.com/PedrinhoRDO/CapturaURL/issues) · [Usar pelo terminal](CONTRIBUTING.md#terminal-e-automação) · [Contribuir com o projeto](CONTRIBUTING.md)

Ao relatar um problema, informe a versão do CapturaURL e os passos para reproduzi-lo. Oculte dados pessoais, caminhos de arquivos e links privados nas capturas.

## Licença

O CapturaURL é software livre sob a [GPL-3.0 ou posterior](LICENSE). O Python incorporado e os demais componentes mantêm suas respectivas licenças.
