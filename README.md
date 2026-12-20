<p align="center">
  <img src="baixador/logo.svg" alt="Logo do CapturaURL" width="92" height="92">
</p>

<h1 align="center">CapturaURL</h1>

Salve vídeos em **MP4** ou extraia o áudio em **MP3** ou **M4A** no Windows. Escolha a qualidade, a pasta de destino e quais metadados manter em cada arquivo.

**[Baixar o instalador para Windows x64](https://github.com/PedrinhoRDO/CapturaURL/releases/latest/download/CapturaURL-Setup.exe)** · [Ver versões e novidades](https://github.com/PedrinhoRDO/CapturaURL/releases)

## Conheça o aplicativo

Confira a prévia da mídia e escolha o formato, a qualidade e a pasta antes de baixar.

![Tela de download com prévia de um vídeo sobre fractais e as opções de privacidade](docs/images/video.png)

| Seleção de coleções | Histórico de downloads | Preferências |
|:---:|:---:|:---:|
| [![Perfil com filtros de conteúdo e datas](docs/images/perfil.png)](docs/images/perfil.png) | [![Histórico com arquivos em MP4, MP3 e M4A](docs/images/historico.png)](docs/images/historico.png) | [![Configurações do tema e das animações](docs/images/preferencias.png)](docs/images/preferencias.png) |

*Clique nas miniaturas para ampliar. As capturas mostram o aplicativo em execução com mídia e dados de demonstração.*

## Instalação

**Se você usa a versão 1.1.1 ou 1.1.2**, feche o CapturaURL e execute o instalador da 1.0 sobre a instalação atual. A numeração foi reiniciada, por isso essas duas versões não oferecem a 1.0 automaticamente.

1. Reserve cerca de **4 GB livres** e mantenha a conexão com a internet durante a instalação.
2. Execute `CapturaURL-Setup.exe`. O instalador inclui Python e baixa os componentes necessários. Você pode instalar sem privilégios de administrador.
3. Abra o menu **Iniciar**, procure **CapturaURL** e abra o aplicativo.

> O instalador ainda não possui assinatura digital Authenticode. Baixe-o pela página oficial de versões. O arquivo `SHA256.txt` está disponível na mesma página para conferir a integridade do download.

## Seu primeiro download

1. Em **Baixar vídeo**, cole um link público de mídia que você tem autorização para baixar e clique em **Verificar**.
2. Confira o título e o autor. Ajuste o nome do arquivo e a pasta de destino.
3. Escolha o formato, a qualidade e o modo de privacidade.
4. Clique em **Baixar agora** para dar prioridade ao item ou em **Adicionar à fila** para colocá-lo no fim da lista. A transferência começa assim que houver uma vaga.

| Para salvar | Formato | Qualidade disponível |
|---|---|---|
| Vídeo | MP4 | Melhor disponível, 1080p, 720p, 480p ou 360p |
| Áudio | MP3 ou M4A | 128, 192 ou 320 kbps |

A resolução depende da mídia original. Por padrão, se o nome já existir, o aplicativo cria uma cópia numerada.

## Organize seus downloads

- **Baixar perfil** permite selecionar vídeos, posts ou destaques quando a fonte oferece esses conteúdos. Use os filtros de data, quantidade e tipo de mídia para limitar a seleção.
- **Fila** mostra o progresso das transferências. Você pode cancelar uma tarefa, remover um item pendente ou repetir um download que falhou.
- **Histórico** permite buscar por título ou autor, abrir a pasta e localizar um arquivo que mudou de lugar.

## Fontes e privacidade

YouTube, Instagram, TikTok, Vimeo e Loom vêm ativados por padrão. Para habilitar outras fontes, abra **Configurações → Fontes e sites**, pesquise pelo nome ou domínio, ative a opção desejada e clique em **Salvar alterações**. Os botões **Salvar alterações** e **Cancelar** aparecem apenas quando há mudanças pendentes.

A disponibilidade varia conforme o site e as permissões de acesso. Cadastrar um domínio por si só não garante que o aplicativo consiga extrair a mídia.

Os quatro modos de privacidade permitem apagar metadados editáveis, substituí-los por valores aleatórios, manter apenas o título básico ou preservar os dados compatíveis com o formato. Esses modos não garantem anonimato. O histórico local registra nomes e caminhos dos arquivos.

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
