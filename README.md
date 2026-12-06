# Conector Yahoo Mail para ChatGPT

Conector MCP de **somente leitura** para pesquisar pelo assunto e abrir mensagens na caixa de entrada do Yahoo Mail. Cada pessoa hospeda e conecta a própria instância. Este repositório não dá acesso a nenhuma conta ou instância existente.

Em 6 de dezembro de 2026, validamos no Dot a busca e a leitura de um e-mail real que só tinha corpo em HTML. O conector converte HTML em texto sem carregar imagens, scripts ou outros recursos remotos. Não baixa anexos, não envia ou apaga mensagens e abre a caixa em modo somente leitura. A senha de aplicativo não é limitada pelo Yahoo a leitura: é o servidor que limita as operações.

## Duas conexões independentes

- **Servidor → Yahoo:** IMAP sobre TLS (`imap.mail.yahoo.com:993`) com endereço completo e uma senha de aplicativo exclusiva. O OAuth oferecido pelo Yahoo não é necessário para esse modo; a permissão de e-mail para integração OAuth continua sendo um caminho separado.
- **ChatGPT → servidor:** chamadas de leitura exigem autorização. Na implantação validada, um Site privado do ChatGPT autentica o titular e chama `/private-mail-bridge` no servidor do Render usando um segredo exclusivo de serviço. Esse segredo não é a senha do Yahoo. Sem `SITES_BRIDGE_KEY`, a rota fica desativada; com a chave habilitada, restrinja o acesso do Site ao titular. Os arquivos da interface e do backend estão aqui; o Site privado e a sua configuração não estão incluídos no repositório.

## Implantar uma instância própria

1. Use um host de contêiner com HTTPS de entrada, saída TCP na porta 993 e armazenamento seguro de segredos. O `Dockerfile` inicia o servidor e o `render.yaml` é um ponto de partida para um único serviço Docker gratuito, com deploy automático desabilitado.
2. Configure `YAHOO_ADDRESS` e injete `YAHOO_APP_PASSWORD` no gerenciador de segredos do host. Use uma senha de aplicativo, nunca a senha principal. Não coloque credenciais no chat, no repositório, em argumentos de shell ou nos logs.
3. Para conectar diretamente a rota `/mcp`, configure um provedor OAuth compatível com o ChatGPT (Authorization Code com PKCE) e defina `MCP_RESOURCE`, `OAUTH_ISSUER`, `OAUTH_JWKS_URL`, `OAUTH_OWNER_SUBJECT` e `OAUTH_CHATGPT_CLIENT_ID`. O token deve ser RS256, ter como audiência a URL HTTPS exata de `/mcp` e incluir `mail.read` no campo `scope` e o cliente em `client_id` ou `azp`. Essa rota foi testada com tokens simulados; a validação real usou o Site privado. Não conecte a caixa usando a opção **Sem autenticação**.
4. Antes de cadastrar a caixa real, confirme que uma chamada anônima a uma ferramenta recebe `401`. Depois, abra **Configurar Yahoo Mail** no plugin, use **Testar conexão** e pesquise um assunto conhecido. O teste de conexão não abre nenhuma mensagem. O painel não recebe senhas; pode apontar para a página do seu serviço via `SETUP_DASHBOARD_URL`.

## Testes e desconexão

Rode `python -m unittest -v` depois de instalar `requirements.txt`. Os testes usam uma caixa simulada, validam os controles de autenticação e verificam que o leitor usa operações que não alteram o estado de leitura.

Para desconectar, desabilite o plugin, revogue a senha de aplicativo no Yahoo e remova o segredo da hospedagem.

[Yahoo IMAP](https://help.yahoo.com/kb/mail/manually-download-yahoo-emails-sln28681.html) · [Senhas de aplicativo](https://my.help.yahoo.com/kb/account/access-yahoo-mail-third-party-apps-sln15241.html) · [Autenticação de plugins no ChatGPT](https://developers.openai.com/plugins/build/auth)
