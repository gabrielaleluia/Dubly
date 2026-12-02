# Dubly v0.1.0

Pipeline local, com GPU NVIDIA, que **baixa, transcreve, traduz, dubla e corta vídeos com IA**. Interface web em português, API FastAPI, tudo em Docker Compose (inclusive no Docker Desktop do Windows com WSL2).

| Função | Script (CLI) | Tela |
|---|---|---|
| Dublar (10 etapas) | `scripts/dublar_v1.py` | `/new` |
| Transcrever (4 etapas) | `scripts/transcrever_v1.py` | `/transcribe` |
| Cortar clipes (manual 3 / viral 6 etapas) | `scripts/clipar_v1.py` | `/cut` |
| Baixar vídeo (yt-dlp) | `scripts/baixar_v1.py` | `/download` |

## Instalação passo a passo

Este guia parte do princípio de que o **Docker Desktop já está instalado** no Windows. Os comandos são para o PowerShell. Todos, menos os do passo 1, rodam **dentro da pasta do projeto**.

### Requisitos

| Item | Mínimo | Testado com |
|---|---|---|
| Sistema | Windows 10 22H2 ou Windows 11, com WSL2 | Windows 11 |
| Docker | Docker Desktop com o backend WSL2 | Docker 29.9 |
| GPU | NVIDIA RTX com 8 GB de VRAM (12 GB ou mais para os modelos grandes) | RTX 5070 Ti, 16 GB |
| Driver NVIDIA | Recente (com suporte a CUDA 12.8) | 616.56 |
| Disco | **~70 GB livres**: imagem de ~45 GB, mais os modelos baixados (até ~25 GB) | |
| RAM | 16 GB (32 GB recomendado) | 64 GB |
| Internet | Para o build, para o primeiro download de cada modelo e para o Edge TTS | |
| Git | Opcional (também dá para baixar o ZIP) | |

### Passo 1: confira o Docker e o WSL2

Abra o Docker Desktop e espere o ícone da baleia ficar parado. Depois, no PowerShell:

```powershell
docker version
```

A saída precisa mostrar as seções `Client` e `Server`. Se aparecer `failed to connect to the docker API`, o Docker Desktop ainda não terminou de abrir.

No Docker Desktop, confira em **Settings → General** se a opção **Use the WSL 2 based engine** está marcada.

### Passo 2: confira se o Docker enxerga a GPU

Este é o teste mais importante antes do build longo:

```powershell
docker run --rm --gpus all ubuntu:24.04 nvidia-smi
```

O resultado esperado é uma tabela com o nome da sua placa, por exemplo `NVIDIA GeForce RTX 5070 Ti`. Se der erro ou a GPU não aparecer:

1. Atualize o driver NVIDIA no Windows (pelo app da NVIDIA ou pelo site).
2. Atualize o Docker Desktop.
3. Reinicie o computador e repita o teste.

Sem esse teste passando, o app até sobe, mas roda tudo na CPU, muito mais devagar.

### Passo 3: baixe o projeto

Com Git:

```powershell
git clone https://github.com/gabrielaleluia/Dubly.git
```

```powershell
cd Dubly
```

Sem Git: baixe o ZIP pelo botão **Code → Download ZIP** do GitHub, extraia e abra o PowerShell na pasta extraída.

O repositório tem um `.gitattributes` que mantém os scripts com quebra de linha LF. Se você editar algum `.sh` no Windows, salve-o em LF (no VS Code, pelo canto inferior direito).

### Passo 4: crie o arquivo de configuração

```powershell
copy .env.example .env
```

Para um primeiro teste, o `.env` funciona sem nenhuma mudança. As variáveis:

| Variável | Para que serve | Quando mudar |
|---|---|---|
| `OLLAMA_HOST` | Onde a API encontra o Ollama | Raramente. O padrão `http://host.docker.internal:11434` aponta para o Ollama no próprio PC |
| `HF_TOKEN` | Token do HuggingFace | Só se for usar a diarização (passo 9) |
| `CORS_ORIGINS` | Endereços que podem usar a API | Se acessar a interface por outro endereço ou porta |
| `MAX_UPLOAD_GB` | Tamanho máximo de upload | Se precisar enviar vídeos maiores que 20 GB |
| `NEXT_PUBLIC_API_URL` | Endereço da API visto pelo navegador | Se acessar de outro computador da rede. É gravado no build da interface, então exige `docker compose build web` depois |
| `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` | Chaves para o modo viral de cortes com IA na nuvem | Só se for usar esses provedores (também dá para digitar a chave na tela) |

O `.env` fica fora do git (está no `.gitignore`), então suas chaves não sobem para o repositório.

### Passo 5: construa as imagens

```powershell
docker compose build
```

O primeiro build leva de **20 a 30 minutos**:

| Etapa | Tempo aproximado |
|---|---|
| Download da imagem base da NVIDIA (~20 GB compactados) | 5 min ou mais, conforme a internet |
| Pacotes Python da API e do ML | 2 a 3 min |
| Motores opcionais (`docker/install_optional.sh`), inclusive a compilação do torchaudio | 10 a 15 min |
| Verificação final e gravação da imagem | 2 a 3 min |
| Interface web (Next.js) | 1 min |

Durante o build, aparecem várias linhas assim:

```text
ERROR: pip's dependency resolver does not currently take into account all the packages that are installed.
nemo-toolkit 3.0.0 requires torch>=2.6.0, but you have torch 2.6.0a0+ecf3bae40a.nv25.1 which is incompatible.
```

**São avisos esperados, não erros.** O motivo está em [Por que o build é assim](#por-que-o-build-é-assim). O build só falha de verdade se a verificação final falhar, e nesse caso o comando termina com `failed to solve`.

Perto do fim, o log mostra o estado de cada motor:

```text
imports essenciais: ok | transformers 4.57.6
opcional bark: ok
opcional nemo.collections.asr: ok
opcional pyannote.audio: ok
opcional demucs: ok
opcional TTS.api: ok
opcional piper: ok
opcional torchaudio: ok
```

Um motor opcional `INDISPONIVEL` não impede o uso: ele só aparece desativado na interface.

### Passo 6: suba o serviço

```powershell
docker compose up -d
```

O `-d` deixa o serviço rodando em segundo plano. Em uns 30 segundos, confira:

```powershell
docker compose ps
```

O esperado é `dubly-api-1` com status `Up ... (healthy)` e `dubly-web-1` com status `Up`.

Abra **http://localhost:3000**. O Dashboard deve mostrar:
- **GPU** com o nome da sua placa;
- **API** online, com a versão.

O Ollama aparece offline até você fazer o passo 8, e isso é normal.

### Passo 7: rode o teste de fumaça

Gera um vídeo de 10 s e passa pelas quatro funções:

```powershell
docker compose exec api python /app/tests/smoke_test.py
```

O resultado esperado:

```text
==== Resultado ====
  OK    baixar
  OK    transcrever
  OK    cortar-manual
  OK    dublar
```

Na primeira vez, ele baixa o Whisper `small` e o M2M100 (~4 GB) e leva alguns minutos. A dublagem usa o Edge TTS, que precisa de internet. O `cortar-viral` só roda se o Ollama estiver ligado.

### Passo 8 (opcional): Ollama, para tradução com LLM e cortes virais

O Ollama roda **no Windows**, fora do Docker.

1. Instale pelo site [ollama.com](https://ollama.com) ou pelo PowerShell:

   ```powershell
   irm https://ollama.com/install.ps1 | iex
   ```

2. Baixe os modelos que o app usa por padrão: o `qwen2.5:14b` traduz na dublagem e o `qwen2.5:7b` analisa os cortes virais.

   ```powershell
   ollama pull qwen2.5:14b
   ```

   ```powershell
   ollama pull qwen2.5:7b
   ```

3. Atualize o Dashboard: o Ollama deve aparecer **online**. Não precisa reiniciar o serviço.

Também dá para baixar e escolher modelos pela tela **Dublar**, no controle do Ollama. Sem o Ollama, a tradução usa o M2M100, que é offline. O app descarrega o modelo do Ollama ao fim de cada job, para liberar a VRAM.

### Passo 9 (opcional): diarização, para vários falantes

1. Crie uma conta no [HuggingFace](https://huggingface.co) e gere um token de leitura em **Settings → Access Tokens**.
2. Aceite os termos de uso de [pyannote/speaker-diarization-3.1](https://huggingface.co/pyannote/speaker-diarization-3.1) e de [pyannote/segmentation-3.0](https://huggingface.co/pyannote/segmentation-3.0).
3. Coloque o token no `.env` (`HF_TOKEN=hf_...`) e aplique:

   ```powershell
   docker compose up -d
   ```

   O `up -d` recria o container da API com a variável nova. Os jobs e os modelos são preservados.

## Operar o serviço

Todos os comandos rodam na pasta do projeto.

### Resumo

| Quero… | Comando | O que acontece |
|---|---|---|
| **Iniciar** | `docker compose up -d` | Sobe a API e a interface em segundo plano. Se já estiverem no ar, não faz nada |
| Ver se está rodando | `docker compose ps` | Lista os containers e o status |
| Acompanhar os logs | `docker compose logs -f api` | Mostra o log da API ao vivo (Ctrl+C para sair; o serviço continua) |
| **Pausar** | `docker compose pause` | Congela os processos na hora. RAM e VRAM **continuam ocupadas** |
| Retomar da pausa | `docker compose unpause` | Continua exatamente de onde parou, inclusive um job no meio |
| **Parar** | `docker compose stop` | Encerra os processos e **libera RAM e VRAM**. Os containers, jobs e modelos ficam |
| Voltar depois de parar | `docker compose start` | Sobe os mesmos containers de novo |
| Reiniciar | `docker compose restart` | Para e sobe de novo; útil se a API travar |
| **Desligar** | `docker compose down` | Para e **remove os containers**. Jobs, modelos e imagens ficam; para voltar, `docker compose up -d` |

### Pausar ou parar?

- **Pausar** (`pause`) serve para liberar a CPU e a GPU por um momento, por exemplo para jogar, sem perder o job em andamento. A memória continua reservada, e o job retoma intacto com `unpause`.
- **Parar** (`stop`) libera toda a memória. Se havia um job rodando, ele é interrompido e aparece como **falhou**. Use **Re-tentar** na tela do job para retomar: ele continua da última etapa concluída, pelo checkpoint.

### Docker Desktop e reinício do Windows

Os containers estão configurados com `restart: unless-stopped`:

- Se você **fechar o Docker Desktop ou reiniciar o Windows** com o serviço no ar, ele volta sozinho quando o Docker Desktop abrir.
- Se você **parou** (`stop`) ou **desligou** (`down`), ele continua parado até você rodar `docker compose up -d`.

Se, depois de reabrir o Docker Desktop, os containers aparecerem como `Up (healthy)` mas http://localhost:3000 recusar a conexão, recrie os containers. Isso preserva os jobs e os modelos:

```powershell
docker compose up -d --force-recreate
```

### Atualizar para uma versão nova do repositório

```powershell
git pull
```

```powershell
docker compose build
```

```powershell
docker compose up -d
```

Se a atualização mexer só em `scripts/`, `api/` ou `web/`, o build leva segundos. Se mexer em `requirements/` ou `docker/`, a instalação dos pacotes é refeita (15 a 20 minutos).

### Resetar

Do mais leve ao mais completo. **Os níveis 1, 2 e 4 apagam dados de forma permanente.**

**1. Apagar o histórico de jobs** (vídeos enviados, resultados e logs). Para apagar um job só, use **Excluir** na tela de Jobs. Para apagar todos:

```powershell
docker compose stop api
```

```powershell
Get-ChildItem .\jobs -Exclude .gitkeep | Remove-Item -Recurse -Force
```

```powershell
docker compose start api
```

**2. Apagar os modelos baixados** (Whisper, M2M100, Parakeet, XTTS etc., até ~25 GB). Eles são baixados de novo no próximo uso:

```powershell
docker compose down -v
```

```powershell
docker compose up -d
```

O `-v` remove o volume `dubly_hf_cache`. A pasta `jobs/` não é afetada, porque fica no seu disco, não num volume.

**3. Reconstruir a imagem do zero**, sem reaproveitar o cache do build. Use quando o build parecer "preso" num estado ruim:

```powershell
docker compose build --no-cache
```

```powershell
docker compose up -d --force-recreate
```

**4. Remover tudo do Docker** (containers, imagens, modelos e cache de build) para recuperar ~70 GB de disco:

```powershell
docker compose down -v --rmi all
```

```powershell
docker image rm nvcr.io/nvidia/pytorch:25.01-py3
```

```powershell
docker builder prune -f
```

Depois disso, voltar a usar exige refazer o [Passo 5](#passo-5-construa-as-imagens) inteiro. A pasta do projeto e a `jobs/` continuam no disco; apague-as à mão se quiser.

### Ollama

O Ollama roda fora do Docker, então os comandos acima não o afetam.

- **Parar:** clique com o botão direito no ícone do Ollama, perto do relógio, e escolha **Quit**.
- **Liberar a VRAM sem parar o Ollama:** `ollama stop <modelo>`, ou o botão "descarregar" na tela Dublar.

## Por que o build é assim

A imagem base `nvcr.io/nvidia/pytorch:25.01-py3` traz um PyTorch compilado pela NVIDIA, com CUDA 12.8, que funciona nas GPUs mais novas (Blackwell, RTX 50xx). A versão dele se chama **`2.6.0a0+…nv25.01`**, uma pré-versão da 2.6. Isso causa dois problemas:

- Muitas bibliotecas exigem `torch>=2.6` e tratam essa versão como menor que 2.6.
- O `pip`, ao instalar essas bibliotecas, tentaria "consertar" isso baixando um torch genérico do PyPI. Esse torch substituiria o da NVIDIA e perderia o suporte certo à GPU.

O [Dockerfile.api](Dockerfile.api) e o [docker/install_optional.sh](docker/install_optional.sh) se protegem disso de cinco formas. **Não remova essas proteções:** cada uma corrige um erro real encontrado ao montar a imagem.

1. **Restrições do pip (`PIP_CONSTRAINT=/opt/constraints.txt`).** Logo no começo do build, as versões de `torch`, `torchvision`, `numpy` e `triton` da imagem são gravadas nesse arquivo. Depois que o ML é instalado, as de `transformers`, `huggingface-hub`, `tokenizers` e `safetensors` também. Assim, nenhum pacote instalado depois consegue trocá-las.
2. **`--no-deps` nos pacotes que puxariam torch.** São `transformers`, `faster-whisper`, `openai-whisper`, `bark`, `nemo_toolkit`, `pyannote.audio`, `demucs` e `coqui-tts`. As dependências que o `--no-deps` pula são instaladas à mão. Por isso aparecem os avisos `pip's dependency resolver...` no log: o pip reclama de metadados (`requires torch>=2.6.0`), mas o código funciona com o torch da NVIDIA.
3. **`transformers` fixado na linha 4.57.** O `transformers` 5.x exige torch ≥ 2.6 "final" e **desativa o PyTorch** ao ver `2.6.0a0`, com a mensagem `Disabling PyTorch because PyTorch >= 2.6 is required`. Isso quebra o M2M100. Junto com ele vão `huggingface-hub<1.0` e `tokenizers<0.23`, as versões que o transformers 4.57 aceita. Ver [requirements/ml-nodeps.txt](requirements/ml-nodeps.txt).
4. **torchaudio compilado a partir do código-fonte.** A wheel do PyPI (`torchaudio==2.6.0`) é compilada para o torch oficial e falha com `undefined symbol: _ZN2at4_ops9fft_irfft4call...` no torch da NVIDIA. Sem torchaudio, Bark, pyannote e XTTS ficam indisponíveis. O build clona `pytorch/audio` na tag da versão do torch e compila só a parte de CPU, em cerca de 1 minuto.
5. **Versões que o NeMo 3.0 exige, nas restrições globais** (topo de `docker/install_optional.sh`). Cada uma corrige um erro real do Parakeet:
   - `lightning`/`pytorch-lightning` **2.4.0**, `hydra-core` 1.3.2 e `omegaconf` 2.3.0. Com o lightning 2.6, o `nv-one-logger` quebrava com `weights_only must be a supertype of typing.Optional[bool]`.
   - `datasets<4` e `pyarrow<20`. O `datasets` 5 puxa um pyarrow que exige NumPy 2 (`pyarrow requires NumPy 2.0 or newer`), e a imagem tem NumPy 1.26.
   - `setuptools<81`. As versões novas removeram o `pkg_resources`, que o pré-processador de áudio do NeMo usa (`No module named 'pkg_resources'`). Esse erro aparece só ao carregar o modelo, não no import. Por isso a verificação do build instancia o pré-processador.
   - Dependências do extra `asr` que o `--no-deps` pula: `kaldialign`, `sacrebleu`, `wandb` e `nv-one-logger-*`.
6. **Dependências do XTTS conforme o metadata do `coqui-tts`.** Ele é instalado com `--no-deps`, então a lista à mão precisa acompanhar o pacote. O `coqui-tts` 0.28 exige `ko-speech-tools` (o tokenizador do XTTS o importa sempre), `coqui-tts-trainer<0.5` e `librosa>=0.11`. Ao atualizar o `coqui-tts`, compare a lista com `importlib.metadata.requires("coqui-tts")`.
7. **Verificação no fim do build.** A etapa final confere três coisas e **interrompe o build** se alguma falhar:
   - o torch não é `+cpu` e tem CUDA;
   - o `transformers` enxerga o torch (`is_torch_available()`);
   - os pacotes essenciais importam.

   Ela também grava `/opt/engines_import.json` com o resultado real de cada motor opcional. A API usa esse arquivo para desativar na interface os que não funcionam. Para dois motores, um import simples passaria mesmo com o motor quebrado, então a verificação vai mais fundo:
   - **NeMo:** instancia o pré-processador de áudio, que é onde aparece o `pkg_resources`.
   - **XTTS:** importa o tokenizador, que é onde aparece o `ko_speech_tools`.

Três ajustes ficaram no código, e não no build:

- **Decodificação do áudio para o Whisper** ([scripts/asr.py](scripts/asr.py), `load_audio_16k`). O áudio é decodificado com o `ffmpeg` e entregue ao faster-whisper como um array. O PyAV mais novo removeu o argumento `metadata_errors`, que o faster-whisper 1.2 ainda usa, e o erro era `open() got an unexpected keyword argument 'metadata_errors'`. Assim, a versão do PyAV não importa, e ele **não** deve ser fixado numa versão antiga: sem wheel pronta, o pip tenta compilá-lo e falha por falta das bibliotecas de desenvolvimento do ffmpeg.
- **Carregamento do M2M100** ([scripts/dub/translate.py](scripts/dub/translate.py)). Dois cuidados:
  - O `transformers` recusa `torch.load` em torch < 2.6 por segurança. Para o torch `2.6.0a0` da NVIDIA, que já traz essa correção, a verificação é liberada só nesse caso.
  - O modelo é carregado do checkpoint `.bin`, e não do safetensors, que perde o peso compartilhado `model.shared.weight`. O erro, nesse caso, era `Cannot copy out of meta tensor`.
- **Fallback de GPU no ASR.** Se o CTranslate2 não tiver kernels para a GPU, a transcrição passa automaticamente para o openai-whisper no PyTorch.

### Ao atualizar versões

A imagem base, o `transformers` e o `huggingface-hub` estão fixados de propósito. Se você trocar a imagem base por uma mais nova, por exemplo a `25.xx` com torch ≥ 2.6 final, é provável que dê para subir o `transformers` para a 5.x e usar a wheel oficial do torchaudio. Teste com o build completo e com o teste de fumaça antes de publicar.

Pacotes sem versão fixa (yt-dlp, edge-tts etc.) acompanham as correções dos sites. Se algum mudar de forma incompatível, a verificação do build ou o teste de fumaça vai acusar.

## Problemas conhecidos

| Sintoma | Causa | Solução |
|---|---|---|
| `docker run --gpus all ... nvidia-smi` não mostra a GPU | Docker Desktop sem suporte a GPU no WSL2, ou driver antigo | Atualize o driver NVIDIA no Windows e o Docker Desktop, e confira se o backend WSL2 está ativo em Settings → General |
| Linhas `ERROR: pip's dependency resolver ... requires torch>=2.6.0` no build | Avisos de metadados, esperados (ver acima) | Nada a fazer. O build só falha se a verificação final falhar |
| Build falha em `Disabling PyTorch because PyTorch >= 2.6 is required` | `transformers` 5.x instalado | Mantenha `transformers>=4.57,<4.58` em `requirements/ml-nodeps.txt` |
| Build falha em `huggingface-hub>=0.34.0,<1.0 is required ... found huggingface-hub==2.x` | Um pacote opcional atualizou o hub | Mantenha a linha que adiciona `huggingface-hub` ao `/opt/constraints.txt` no `Dockerfile.api` |
| `regex>=2025... is required ... found regex==2024...` | `transformers` novo demais para o `regex` da imagem | Mesmo caso do `transformers` 5.x: mantenha a versão 4.57 |
| `undefined symbol ... libtorchaudio.so` | Wheel do torchaudio do PyPI | Mantenha a compilação do torchaudio em `docker/install_optional.sh` |
| Build falha compilando o PyAV (`pkg-config could not find libraries ['avformat', ...]`) | PyAV fixado numa versão sem wheel pronta | Deixe `av>=12` sem limite superior em `requirements/core.txt` |
| Job falha com `open() got an unexpected keyword argument 'metadata_errors'` | Código antigo do ASR usando o PyAV direto | Use o `scripts/asr.py` atual (decodifica com ffmpeg) |
| Job falha com `Cannot copy out of meta tensor` na tradução | M2M100 carregado do safetensors | Use o `scripts/dub/translate.py` atual (`use_safetensors=False`) |
| Parakeet indisponível; no build aparece `weights_only must be a supertype of typing.Optional[bool]` | `lightning` mais novo que 2.4.0 | Mantenha as restrições do NeMo no topo de `docker/install_optional.sh` |
| Parakeet falha com `pyarrow requires NumPy 2.0 or newer` | `datasets` 5 e `pyarrow` novo | Mantenha `datasets<4` e `pyarrow<20` |
| Parakeet falha com `Can't instantiate abstract class ASRModel` | Esconde o erro real, em geral `No module named 'pkg_resources'` | Mantenha `setuptools<81` |
| "Clonar voz" (XTTS) falha com `No module named 'ko_speech_tools'` | O `coqui-tts` 0.28 usa o `ko-speech-tools` no tokenizador do XTTS, para qualquer idioma; ele substituiu o antigo `hangul_romanize` | Mantenha o grupo `xtts` de `docker/install_optional.sh` alinhado ao metadata do `coqui-tts`: `ko-speech-tools`, `coqui-tts-trainer<0.5`, `librosa>=0.11`, além de `cutlet`/`fugashi` (japonês) e `spacy-pkuseg` (chinês). A verificação do build importa o tokenizador, não só o `TTS.api` |
| Primeiro job com Parakeet parece travado em "Transcrição" | Download do modelo (~2,4 GB na v2) e montagem do NeMo | Aguarde. Nas execuções seguintes o modelo já está no cache |
| Scripts `.sh` falham com `$'\r': command not found` | Arquivos salvos com CRLF no Windows | O `.gitattributes` força LF. Se editou fora do git, converta para LF (o Dockerfile já roda `sed -i 's/\r$//'` nos scripts de `docker/`) |
| Edge TTS gera trechos em silêncio | Sem internet (o Edge TTS é online) | Use Piper ou Bark, que funcionam offline |
| Jobs lentos ou `CUDA out of memory` | Outro programa usando a GPU, ou modelos grandes demais para a VRAM livre | Feche jogos e outros apps de GPU. Use Whisper `large-v3-turbo` ou `medium` e o M2M100 418M |
| VRAM continua alta depois do job | O Ollama mantém o modelo carregado (`llama-server.exe` no `nvidia-smi`) | O app descarrega o modelo ao fim da tradução e da análise viral. Para liberar na hora, use "descarregar" no controle do Ollama ou rode `ollama stop <modelo>`. Os jobs do pipeline devolvem toda a VRAM ao terminar |
| RAM do Windows continua alta (`vmmemWSL`) depois dos jobs | O Linux do WSL2 guarda cache de disco e o devolve ao Windows aos poucos | Veja [Memória](#memória-ram-e-vram) |
| Interface mostra "API offline" | API ainda subindo (carrega na primeira chamada) ou `NEXT_PUBLIC_API_URL` errado | Aguarde e confira `docker compose logs api`. Se mudar a URL, refaça o build do `web` |

## Memória (RAM e VRAM)

**VRAM.** Cada job roda num subprocesso separado. Ao terminar, o processo sai e **toda a VRAM usada pelo Whisper, M2M100, TTS etc. é devolvida**. Medido: 2.264 MiB antes de um job com Parakeet e 2.266 MiB depois. Durante o job, os modelos também são liberados entre as etapas.

O que pode continuar ocupando a GPU:
- **Ollama.** Ele mantém o modelo carregado para responder rápido. O app descarrega o modelo assim que a tradução ou a análise viral termina. Ao usar o Ollama por fora do app, ele fica carregado por 5 minutos por padrão. No `nvidia-smi`, aparece como `llama-server.exe`.
- **Outros apps do Windows.** NVIDIA Broadcast, navegadores, Discord, jogos etc. somam 1 a 3 GB.

**RAM.** O Docker Desktop roda numa máquina virtual WSL2, o processo `vmmemWSL` no Gerenciador de Tarefas. O Linux dessa VM usa a RAM livre como cache de disco (vídeos, modelos), e o WSL2 só a devolve ao Windows aos poucos. Por isso a RAM parece "presa" depois dos jobs. Não é vazamento: a memória fica disponível para o próximo job.

Para o WSL2 devolver a memória mais rápido, crie ou edite `%UserProfile%\.wslconfig` no Windows:

```ini
[wsl2]
# Teto de RAM da VM do Docker (ajuste ao seu PC)
memory=24GB

[experimental]
# Libera o cache de disco do Linux quando a VM fica ociosa
autoMemoryReclaim=dropCache
```

Depois, reinicie o WSL. Isso para o Docker Desktop, que precisa ser aberto de novo em seguida:

```powershell
wsl --shutdown
```

Se, depois de reabrir o Docker Desktop, os containers aparecerem como `Up (healthy)` mas http://localhost:3000 e :8000 recusarem a conexão, o encaminhamento de portas ficou desatualizado. Recrie os containers; os jobs e os modelos ficam preservados nos volumes:

```powershell
docker compose up -d --force-recreate
```

## Arquitetura

- `web/`: Next.js 16 (App Router), React 19, Tailwind 4, saída `standalone`, porta 3000. O navegador fala **direto** com a API (`NEXT_PUBLIC_API_URL`), então uploads de vários GB não passam pelo proxy do Next.
- `api/`: FastAPI + uvicorn, porta 8000.
  - `server.py`: rotas REST e WebSocket.
  - `job_manager.py`: fila com um worker e subprocessos.
  - `model_manager.py`: modelos, vozes e Ollama.
  - `system_monitor.py`: GPU, CPU, RAM e disco.
  - `stats_tracker.py`: ETAs aprendidos.
  - `progress.py`: progresso lido do log.
  - `uploads.py`: upload em streaming.
- `scripts/`: os pipelines, independentes da API. `catalog.py` é a fonte única de idiomas, vozes e presets.
- `jobs/`: persistência em disco, sem banco de dados. Cada job em `jobs/{id}/` tem `config.json`, `output.log`, `stage_times.json`, `dub_work/checkpoint.json` e as saídas. Os uploads ficam em `jobs/uploads/` e as estatísticas em `jobs/pipeline_stats.json`.

### Retomada

Cada etapa grava `checkpoint.json` (`last_step`, `last_step_num`, `next_step`, `timestamp`). Ao reiniciar, o script lê esse arquivo e pula o que já foi feito, reaproveitando `asr.json`, `asr_trad.json` e os `seg_XXXX.wav`. O botão **Re-tentar** continua da etapa interrompida. Reiniciar a API não perde o histórico: os jobs são recarregados do disco, e os que falharam mas têm saída são recuperados como concluídos.

### Execução dos jobs

Por padrão, cada job roda como subprocesso no próprio container da API, um por vez, para não disputar a VRAM. Com `JOB_EXECUTION=docker`, a API chama `docker run --gpus all dubly:gpu`. Isso exige o CLI do Docker e o socket montados no container, além de `JOBS_HOST_DIR` com o caminho de `./jobs` no host.

## Uso pela linha de comando

Dentro do container (`docker compose exec api bash`) ou num Python com as dependências:

```bash
python scripts/dublar_v1.py --in "https://youtu.be/…" --tgt pt --outdir jobs/teste --tipo palestra
python scripts/dublar_v1.py --in video.mp4 --src en --tgt es --tts piper --sync extend --manter-fundo
python scripts/transcrever_v1.py --in video.mp4 --outdir jobs/t1 --model large-v3-turbo
python scripts/clipar_v1.py --in video.mp4 --outdir jobs/c1 --mode manual --timestamps "00:10-00:45, 01:20-02:00"
python scripts/clipar_v1.py --in video.mp4 --outdir jobs/c2 --mode viral --num-clips 5 --llm-provider ollama --llm-model qwen2.5:7b
python scripts/baixar_v1.py --url "https://…" --outdir jobs/d1 --quality 720p
```

`python scripts/dublar_v1.py --help` lista todas as opções:

- presets: `--qualidade`, `--tipo`
- ASR: `--asr`, `--whisper-model`
- tradução: `--tradutor`, `--large-m2m`, `--no-truncate`
- voz: `--tts`, `--voz`, `--vozes-falantes`, `--clonar-voz`
- sincronização: `--sync`, `--maxstretch`, `--tolerance`
- áudio: `--manter-fundo`
- reprodutibilidade: `--seed`

## Motores

- **ASR:**
  - faster-whisper (VAD, beam 5, float16). Se o CTranslate2 não tiver CUDA para a GPU, usa o openai-whisper no PyTorch.
  - NVIDIA Parakeet (só inglês). O padrão é o **`parakeet-tdt-0.6b-v2`**: devolve o texto com pontuação e maiúsculas, o que melhora a divisão em frases antes da tradução, e é menor e mais rápido que os `1.1b`. Os modelos `parakeet-tdt-1.1b`, `ctc-1.1b` e `rnnt-1.1b` continuam disponíveis, mas devolvem tudo em minúsculas e sem pontuação. Tudo roda localmente na GPU; o modelo é baixado do HuggingFace na primeira vez.
- **Tradução:**
  - M2M100: 418M, ou 1.2B com 6 GB ou mais de VRAM.
  - Ollama: com contexto, e fallback para o M2M100 após 5 falhas seguidas.
  - Em ambos: proteção de termos técnicos, glossário, correções de tradução literal e ajuste do texto à duração pela tabela de CPS.
- **Voz:**
  - Edge TTS (exige internet).
  - Bark (GPU, offline).
  - XTTS (clona a voz original).
  - Piper (CPU, offline).
  - Com vários falantes, cada um recebe uma voz diferente, que pode ser escolhida na interface.
- **Sincronização:**
  - `smart`
  - `fit` (rubberband, com fallback para `atempo`)
  - `pad`
  - `none`
  - `extend` (congela quadros do vídeo para esperar a fala)
- **Áudio original:** `--manter-fundo` separa voz e fundo com o Demucs e mixa a música e o ambiente sob a dublagem.

Estado dos motores na imagem atual (validado com `nvcr.io/nvidia/pytorch:25.01-py3` numa RTX 5070 Ti):

| Motor | Estado |
|---|---|
| Whisper (faster-whisper em CUDA float16), M2M100, Edge TTS | ok, essenciais |
| Bark, XTTS, Piper, pyannote (diarização), Demucs (fundo) | ok |
| NeMo / Parakeet (`parakeet-tdt-0.6b-v2`) | ok |

Motores opcionais que não instalam ou não importam aparecem como indisponíveis na interface. Dentro da imagem, `/opt/engines.txt` resume a instalação de cada grupo e `/opt/engines_import.json` registra o resultado real de cada import.

**Qualidade da tradução:** o M2M100 418M é rápido mas fraco, e às vezes omite frases curtas ou traduz termos ao pé da letra. Para dublagens de verdade, use o **M2M100 1.2B** ou o **Ollama**, que traduz com o contexto das falas anteriores.

## Segurança

- Upload gravado em disco em blocos de 1 MB, com limite `MAX_UPLOAD_GB` (padrão 20), lista de extensões permitidas e nome de arquivo sanitizado.
- CORS restrito a `CORS_ORIGINS`.
- Chaves de API de LLM digitadas na interface ficam só na memória da API, nunca em `config.json`.

## Testes

```powershell
python -m pip install -r requirements/local-dev.txt
python -m pytest tests/test_unit.py -q
```

Teste de fumaça com um vídeo de 10 s gerado na hora, rodando as quatro funções:

```powershell
docker compose exec api python /app/tests/smoke_test.py
```

```powershell
docker compose exec api python /app/tests/smoke_test.py --cli
```

## API

- `GET /api/health`, `/api/system/status`, `/api/stats`
- `GET /api/models/options`, `/api/models/ollama`, `POST /api/models/ollama/unload`, `/api/ollama/{status,start,stop,pull}`
- `POST /api/jobs` e `/api/jobs/upload` (dublagem), `/api/jobs/transcribe[/upload]`, `/api/jobs/cut[/upload]`, `/api/jobs/download`. Uploads usam `multipart` com `file` e `config_json`.
- `GET /api/jobs`, `/api/jobs/{id}`, `/logs`, `/transcript?format=srt|txt|json`, `/transcript-summary`, `/video-summary`, `/subtitles?lang=orig|trad`, `/metrics`, `/report/{quality_metrics.json|segments.csv|logs.json}`, `/clips`, `/clips/{nome}`, `/clips/zip`, `/download`, `/download-file`
- `POST /api/jobs/{id}/retry`, `POST /api/jobs/{id}/move` (`{"position": 1}` ou `{"direction": "up"}`), `DELETE /api/jobs/{id}` (cancela), `DELETE /api/jobs/{id}?delete=true` (apaga)
- WebSocket `/ws/jobs/{id}`: estado inicial e depois os eventos `created`, `started`, `progress` (a cada 2 s), `finished`, `cancelled` e `queue`. Responde `ping` com `pong`.

A documentação interativa fica em http://localhost:8000/docs.
