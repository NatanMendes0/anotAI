# anotAI para macOS e Windows

O anotAI grava o microfone e o áudio do computador em faixas separadas, transcreve com Whisper e organiza notas, resumos e conversas. Os dois sistemas usam a mesma interface em `ui/` e a mesma biblioteca em Python. A base veio do AnotAI-Windows, revisão `6af4e62`.

## Instalação

- **Mac com Apple Silicon e macOS 14 ou posterior** — extraia o ZIP e arraste anotAI.app para Aplicativos. O pacote de desenvolvimento tem assinatura local. Em Ajustes do Sistema → Privacidade e Segurança, permita o microfone e a gravação da tela e do áudio do sistema. Reabra o app se o macOS solicitar. Para atualizar, substitua o aplicativo.
- **Windows 10 ou 11 x64** — execute o instalador ou extraia o ZIP completo e abra AnotAI.exe. Mantenha a pasta _internal junto do executável. A interface usa o [WebView2](https://developer.microsoft.com/microsoft-edge/webview2/).

## Primeira reunião

Escolha a biblioteca e revise Configurações → Gravação. Clique em **Nova reunião**, fale ao microfone e confira os dois medidores enquanto reproduz áudio. Teste Pausar, Retomar e Parar. Abra a reunião para conferir as notas e as faixas **Meu microfone** e **Áudio computador**. Use **Retomar gravação** para continuar no mesmo registro. O controle flutuante permite anotar ao alternar de aplicativo.

Os pacotes incluem o Whisper Base multilíngue. A transcrição local funciona sem conta. Ao escolher serviços na nuvem, o aplicativo envia áudio ou texto ao provedor configurado. As chaves ficam no Chaves do macOS ou protegidas por DPAPI no Windows. O servidor MCP é opcional. Sua configuração fica em Configurações → Servidor MCP.

Use ⌘ no Mac ou Ctrl no Windows com N para iniciar, ponto para parar e vírgula para abrir as configurações.

## Biblioteca

A seleção anterior de pasta tem prioridade. O Windows mantém o perfil em %LOCALAPPDATA%\\AnotAI e usa Documentos\\AnotAI como biblioteca padrão. No Mac, o perfil da versão Python fica em `~/Library/Application Support/anotAI Python` e contém a pasta Biblioteca. Para trazer reuniões da versão nativa do Mac ou de outra máquina, faça uma cópia da biblioteca e use Configurações → Geral → Alterar pasta → Importar biblioteca existente. Não edite a mesma biblioteca simultaneamente em dois aparelhos.

## Desenvolvimento

Use Python 3.11 ou 3.12 em ambiente virtual. Instale com `python -m pip install -r requirements.txt` e execute `python launch.py`. Rode `python -m unittest discover -s tests -v` e `python launch.py --ui-smoke resultado.json`. Node.js permite testar também o desenho dos medidores.

No Mac, instale as ferramentas de linha de comando do Xcode. Com o ambiente virtual ativo, execute na raiz do projeto

```sh
python -m pip install 'cmake<4' pyinstaller
bash packaging/whisper-mac.sh
python -m PyInstaller --distpath dist/unificado --workpath build/unificado packaging/macOS.spec
dist/unificado/anotAI.app/Contents/MacOS/anotAI --ui-smoke resultado.json
ditto -c -k --keepParent dist/unificado/anotAI.app dist/anotAI-macOS-arm64.zip
```

No Windows, o [workflow](.github/workflows/build-windows.yml) compila o Whisper, confere o modelo, testa a interface e a atualização com dados anteriores e gera o instalador e o ZIP. Somente tags de versão acionam a publicação.

## Créditos

[AnotAI para macOS](https://github.com/NatanMendes0/AnotAI-macos) · [AnotAI para Windows](https://github.com/NatanMendes0/AnotAI-Windows) · [Muesli](https://github.com/NatanMendes0/muesli-windows) · [whisper.cpp](https://github.com/ggml-org/whisper.cpp) · [Licença MIT](LICENSE)
