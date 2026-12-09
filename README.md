<p align="center">
  <img src="docs/img/icon.png" width="96" alt="">
</p>

<h1 align="center">Health Connect</h1>

<p align="center">
  Os dados do relógio, do celular direto para o computador.<br>
  Sem nuvem, sem conta, só a rede Wi-Fi de casa.
</p>

<p align="center">
  <img src="docs/img/summary.png" width="860" alt="Tela de resumo do app desktop">
</p>

## Como funciona

```
Relógio ──► Health Connect (Android) ──► app HealthConnectPC ──Wi-Fi/TLS──► PC (Linux)
                                                                            ├─ receptor (systemd)
                                                                            └─ app GTK com os gráficos
```

- O app Android lê passos, frequência cardíaca, sono, oxigênio no sangue e exercícios do Health Connect.
- A cada 30 minutos, só no Wi-Fi, envia o que é novo para o PC.
- O PC grava tudo num SQLite local e mostra os gráficos.
- Nenhum dado sai da rede de casa.

## Telas

### App no PC

| Atividade | Coração |
|---|---|
| ![Atividade](docs/img/activity.png) | ![Coração](docs/img/heart.png) |

| Sono | Exercícios |
|---|---|
| ![Sono](docs/img/sleep.png) | ![Exercícios](docs/img/exercise.png) |

As imagens usam dados de demonstração (`./run.sh demo`).

### App no celular

| Tela principal | Parear com o computador | Código de pareamento |
|---|---|---|
| <img src="docs/img/phone-main.png" width="260"> | <img src="docs/img/phone-pair.png" width="260"> | <img src="docs/img/phone-code.png" width="260"> |

### Configurações no PC

| Celular | Parear celular |
|---|---|
| ![Configurações: celular](docs/img/settings-phone.png) | ![Código de pareamento](docs/img/settings-pair.png) |

<p align="center"><img src="docs/img/settings-sync.png" width="640" alt="Configurações: sincronização"></p>

Nas capturas do celular, o nome do PC, o IP e a impressão digital estão borrados. As do PC usam valores fictícios.

## Segurança

- A conexão é HTTPS com um certificado gerado no próprio PC. O celular fixa a impressão digital no pareamento e recusa qualquer outro certificado.
- O pareamento usa um código de 6 dígitos que vale 5 minutos.
- Cada celular recebe um token próprio. O PC guarda só o hash, e dá para remover o aparelho a qualquer momento.
- O receptor só aceita conexões vindas da rede local.

## PC (Linux)

### Instalar (Ubuntu/Debian)

Baixe o `health-connect_1.0_all.deb` em [Releases](../../releases) e abra com dois cliques. A Central de Aplicativos instala as dependências.

O app aparece no menu como **Health Connect**. O receptor sobe sozinho ao abrir o app e, a partir do próximo login, junto com a sessão. Os dados ficam em `~/.local/share/health-connect/`.

### Rodar do código

Requisitos: Python 3.11+, GTK 4, libadwaita (PyGObject), `openssl` e `avahi-utils`.

```bash
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 openssl avahi-utils
```

Rodar:

```bash
cd desktop
./run.sh           # app com os gráficos
./run.sh ingest    # receptor dos dados do celular (porta 8766)
./run.sh demo      # gera 45 dias de dados de exemplo
```

Receptor como serviço do usuário:

```bash
cp desktop/health-connect-ingest.service ~/.config/systemd/user/
systemctl --user enable --now health-connect-ingest
```

Os dados ficam em `desktop/data/` (fora do Git).

Gerar o `.deb`:

```bash
packaging/build-deb.sh 1.0   # sai em dist/
```

## Android

Requisitos: Android 11+ com o app Health Connect.

```bash
cd android
ANDROID_HOME=~/Android/Sdk ./gradlew assembleDebug
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

O APK pronto está em [Releases](../../releases).

Para parear:

1. No PC, abra o app e clique em **Parear celular** para gerar o código.
2. No celular, toque em **Parear com o computador**.
3. Escolha o PC na lista (ou digite o IP) e informe o código.

## Estrutura

```
android/   app Android (Kotlin)
desktop/   receptor, app GTK e versão web (Python)
docs/      imagens do README
packaging/ script do pacote .deb
```
