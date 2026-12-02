#!/usr/bin/env bash
# Instala os motores opcionais sem nunca trocar o PyTorch da imagem NVIDIA.
# Cada grupo e independente: se um falhar, o build continua e o motor aparece
# como indisponivel em /api/models/options.
set -u
PIP="python -m pip install --no-cache-dir"
NODEPS="$PIP --no-deps"
REPORT=/opt/engines.txt
: > "$REPORT"

# Versoes que o NeMo 3.0 exige e que nenhum grupo pode trocar depois (vao para as
# restricoes globais do pip). Cada uma corrige um erro real:
#  - lightning > 2.4 quebra o nv-one-logger ("weights_only must be a supertype of Optional[bool]")
#  - datasets 5 puxa pyarrow que exige NumPy 2 (a imagem tem NumPy 1.26)
#  - setuptools >= 81 removeu pkg_resources, usado pelo pre-processador de audio do NeMo
cat >> /opt/constraints.txt <<'EOF'
lightning==2.4.0
pytorch-lightning==2.4.0
hydra-core==1.3.2
omegaconf==2.3.0
datasets<4
pyarrow<20
setuptools<81
EOF
$PIP "setuptools>=70,<81"

group() {  # group <nome> <comando>
  local name="$1"; shift
  echo "==== [opcional] $name ===="
  if bash -c "$*"; then
    echo "$name: ok" >> "$REPORT"
  else
    echo "AVISO: o grupo opcional '$name' falhou; o motor ficara indisponivel" | tee -a "$REPORT"
  fi
}

# httpx2 e hf-xet: o huggingface-hub (instalado com --no-deps) precisa deles para baixar modelos
group "huggingface-hub extras" "$PIP \"httpx2\" \"hf-xet\""

# torchaudio compilado contra o torch da imagem. A wheel do PyPI e incompativel em binario
# com o torch 2.6.0a0 da NVIDIA (undefined symbol em libtorchaudio.so). So CPU: e o que
# Bark, pyannote, XTTS e Demucs usam.
TORCH_BASE=$(python -c "import torch;print(torch.__version__.split('+')[0].split('a')[0])")
group "torchaudio" "python -c 'import torchaudio' 2>/dev/null || ( \
  rm -rf /tmp/audio && git clone --depth 1 --branch v${TORCH_BASE} https://github.com/pytorch/audio /tmp/audio && cd /tmp/audio && \
  USE_CUDA=0 USE_FFMPEG=0 BUILD_SOX=0 BUILD_RNNT=0 BUILD_CTC_DECODER=0 MAX_JOBS=\$(nproc) \
  python -m pip install --no-deps --no-build-isolation . && cd / && rm -rf /tmp/audio && \
  python -c 'import torchaudio, torchaudio.functional; print(\"torchaudio\", torchaudio.__version__)' )"

# Bark (TTS expressivo em GPU)
group "bark" "$NODEPS \"encodec>=0.1.1\" \"git+https://github.com/suno-ai/bark.git\" && $PIP \"boto3\""

# NVIDIA NeMo / Parakeet (ASR em ingles)
group "nemo" "$NODEPS \"nemo_toolkit[asr]>=3.0,<3.1\" \"pytorch-lightning==2.4.0\" \"lightning==2.4.0\" \"torchmetrics>=1.0\" \"lightning-utilities\" \"lhotse>=1.33\" \
    \"datasets>=3.2,<4\" \"pyarrow>=15,<20\" && \
  $PIP \"hydra-core==1.3.2\" \"omegaconf==2.3.0\" \"kaldialign\" \"sacrebleu\" \"wandb\" \
  \"jiwer>=3.0\" \"librosa>=0.10\" \"ruamel.yaml\" \"wrapt\" \"editdistance\" \
  \"kaldiio\" \"kaldi-python-io\" \"marshmallow\" \"pydub\" \"texterrors\" \"whisper_normalizer\" \"webdataset\" \
  \"braceexpand\" \"text-unidecode\" \"inflect\" \"cloudpickle\" \"fiddle\" \"wget\" \"pandas\" \"scikit-learn\" \
  \"intervaltree\" \"lilcom\" \"cytoolz\" \"tabulate\" \"onnx\" \"pyannote.core\" \"pyannote.metrics\" \"resampy\" \
  \"datasets\" \"sacremoses\" && \
  ( $PIP \"nv-one-logger-core\" \"nv-one-logger-training-telemetry\" \"nv-one-logger-pytorch-lightning-integration\" \
    || $NODEPS \"nv-one-logger-core\" \"nv-one-logger-training-telemetry\" \"nv-one-logger-pytorch-lightning-integration\" ) && \
  python -c 'import nemo.collections.asr; from nemo.collections.asr.modules import AudioToMelSpectrogramPreprocessor as P; P(); print(\"nemo asr + preprocessador: ok\")'"

# pyannote.audio (diarizacao) - pacotes que dependem do torch vao com --no-deps
group "pyannote" "$NODEPS \"pyannote.audio>=3.3,<4\" \"asteroid-filterbanks>=0.4\" \"pyannote.core>=5\" \"pyannote.database>=5\" \
  \"pyannote.metrics>=3.2\" \"pyannote.pipeline>=3\" \"pytorch-metric-learning>=2.1\" \"speechbrain>=1.0,<1.1\" \
  \"torch-audiomentations>=0.11\" \"torch-pitch-shift\" \"julius\" \"torchmetrics>=1.0\" \"lightning>=2.2\" \
  \"pytorch-lightning>=2.2\" \"lightning-utilities\" && \
  $PIP \"rich\" \"semver\" \"tensorboardX\" \"omegaconf>=2.3\" \"hyperpyyaml\" \"joblib\" \"sortedcontainers\" \"pandas\" \
  \"scikit-learn\" \"docopt\" \"tabulate\" \"typer\" \"primePy\" \"optuna\" \"sympy\""

# Demucs (separacao de voz e fundo)
group "demucs" "$NODEPS \"demucs>=4.0.1\" \"openunmix\" \"julius\" \"dora-search\" && $PIP \"lameenc\" \"treetable\" \"retrying\" \"submitit\" \"cloudpickle\" \"omegaconf\""

# Coqui XTTS (fork mantido 'coqui-tts', importado como TTS). As dependencias seguem o
# metadata do coqui-tts 0.28: o tokenizador do XTTS importa ko_speech_tools para QUALQUER
# idioma (sem ele a clonagem falha com "No module named 'ko_speech_tools'"); cutlet/fugashi
# servem ao japones e spacy-pkuseg/pypinyin/jieba ao chines.
group "xtts" "$NODEPS \"coqui-tts>=0.28,<0.29\" \"coqui-tts-trainer>=0.4,<0.5\" \"encodec\" && \
  $PIP \"coqpit-config>=0.2.5,<0.3\" \"anyascii>=0.3\" \"num2words>=0.5.14\" \"inflect>=5.6\" \"librosa>=0.11\" \
  \"pysbd>=0.3.4\" \"monotonic-alignment-search>=0.1\" \"matplotlib>=3.8.4\" \"pandas\" \"cython\" \
  \"ko-speech-tools>=0.1\" \"cutlet>=0.2\" \"fugashi[unidic-lite]>=1.3\" \"spacy-pkuseg>=1.0.1\" \
  \"gruut[de,es,fr]>=2.4\" \"jieba\" \"pypinyin>=0.40\" \"spacy>=3\" && \
  python -c 'from TTS.tts.layers.xtts.tokenizer import VoiceBpeTokenizer; print(\"xtts tokenizer: ok\")'"

# Piper (TTS leve em CPU, offline)
group "piper" "$PIP \"piper-tts>=1.3\""

echo "==== Resumo dos motores opcionais ===="
cat "$REPORT"
exit 0
