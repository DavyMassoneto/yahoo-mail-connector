# Conector privado para Yahoo Mail

Código-fonte para implantação. Esta versão não está publicada e não foi validada com uma conta Yahoo real.

## Fluxo

- **ChatGPT → servidor:** OAuth 2.1 de um provedor de identidade configurado para o conector. O servidor exige um token RS256 não expirado, com emissor, audiência, cliente, titular e permissão esperados. A configuração deve permitir autorização apenas ao titular configurado. Nenhum acesso anônimo às ferramentas.
- **Servidor → Yahoo:** endereço completo e senha de aplicativo exclusiva, por IMAP sobre TLS. O conector só expõe busca por assunto e leitura da caixa de entrada. Abre a pasta em modo somente leitura, busca sem marcar e-mails como lidos e não mantém cópia da caixa. A proteção de leitura é do servidor, não um escopo da senha de aplicativo do Yahoo. Esta versão devolve texto simples; mensagens só em HTML e anexos não são retornados.
- O módulo IMAP mantém uma função separada para OAuth do Yahoo. O deploy atual usa senha de aplicativo e não depende dessa liberação.

## Preparar o deploy

1. Escolha um serviço de contêiner com HTTPS de entrada, saída TCP para `imap.mail.yahoo.com:993` e um gerenciador de segredos. Use o Dockerfile. Não publique uma imagem com senhas.
2. Configure um provedor OAuth compatível com ChatGPT, usando Authorization Code com PKCE. Registre o cliente do ChatGPT e o redirecionamento indicado na configuração do plugin. Configure um recurso com audiência igual à URL HTTPS completa terminada em `/mcp` e escopo `mail.read`. Seu provedor precisa emitir access tokens RS256 que informem o escopo em `scope` e o cliente em `client_id` ou `azp`. Restrinja o acesso ao titular escolhido.
3. Defina `MCP_RESOURCE`, `OAUTH_ISSUER`, `OAUTH_JWKS_URL`, `OAUTH_OWNER_SUBJECT`, `OAUTH_CHATGPT_CLIENT_ID` e `YAHOO_ADDRESS`. Use as URLs exatas do provedor; barras finais podem fazer parte do emissor. Injete `YAHOO_APP_PASSWORD` pelo gerenciador de segredos. Não coloque a senha no chat, em argumentos do shell, nos logs, no ZIP ou no repositório.
4. No ChatGPT Web, adicione um servidor MCP personalizado com a URL `/mcp` e OAuth. Não use a opção sem autenticação. Instale como plugin privado. A conta Yahoo não é cadastrada na tela do ChatGPT nesta modalidade; a senha é provisionada no serviço hospedado.

## O que foi e o que falta testar

- `python -m unittest -v`: servidor HTTP e IMAP simulado, token do titular e rejeições de token, leitura sem alterar estado e ausência de credencial nos resultados.
- Antes de considerar pronto: validar a imagem no host, autenticação ChatGPT de ponta a ponta, rejeição de acesso de outra conta, e a saída TCP até o Yahoo. Com a conta de teste, buscar um assunto conhecido e abrir a mensagem real no Dot, verificando se ela mantém o estado original de leitura.
- Para desconectar: desabilite o plugin, revogue a senha de aplicativo no Yahoo e remova o segredo do provedor.

Referências: [Yahoo IMAP](https://help.yahoo.com/kb/mail/manually-download-yahoo-emails-sln28681.html) · [Senhas de app](https://my.help.yahoo.com/kb/account/access-yahoo-mail-third-party-apps-sln15241.html) · [Autenticação de plugins](https://developers.openai.com/plugins/build/auth)

## Render

O arquivo render.yaml declara um único serviço Docker gratuito, com deploy automático desabilitado. Nenhum valor de credencial deve ser enviado ao repositório; configure-o no painel do serviço. Cada pessoa deve implantar a sua própria instância, com sua própria configuração e credenciais.

## Configuração no ChatGPT

O comando **Configurar Yahoo Mail** abre um painel com os links para as etapas de segurança e um botão **Testar conexão**. O botão testa login e abertura da caixa em modo somente leitura, sem buscar mensagens. O painel não recebe a senha. O administrador do serviço pode definir `SETUP_DASHBOARD_URL` para a página do serviço em `https://dashboard.render.com`; o valor não é usado para autenticação.
