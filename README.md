# ThinkVoice-Santral: Evaluation Code

Evaluation code for **ThinkVoice-Santral**, a Turkish call center ASR evaluation set
([ThinkVoiceAI/ThinkVoice-Santral](https://huggingface.co/datasets/ThinkVoiceAI/ThinkVoice-Santral)):
8 customer service scenarios in 4 domains, 1,759 customer segments from 104 telephone calls (2.45 h, 8 kHz),
recorded under a standard and a challenging condition.

Paper: [arXiv:2612.36347](https://arxiv.org/abs/2612.36347)

The transcripts of every evaluated system are in `results/`, so the reported numbers can be reproduced
without any API key:

```bash
pip install -r requirements.txt
python evaluate.py
```

## Results

WER and CER (%) after text normalization. The full tables by
condition, domain, scenario and content tag are in `results/tables/`.

| Provider | Model | WER | CER | WER standard | WER challenging |
|---|---|---|---|---|---|
| Soniox | stt-async-v6 | 9.44 | 4.80 | 6.42 | 17.81 |
| Deepgram | nova-3 | 10.68 | 6.02 | 5.41 | 25.34 |
| Google | gemini-transcribe-1 | 11.90 | 7.55 | 6.87 | 25.90 |
| ElevenLabs | scribe_v3 | 12.34 | 6.77 | 7.45 | 25.94 |
| OpenAI | gpt-transcribe | 13.73 | 7.91 | 8.09 | 29.37 |
| AssemblyAI | assemblyai-stt-3-7 | 14.39 | 7.05 | 9.53 | 27.88 |
| Speechmatics | enhanced | 15.32 | 8.95 | 10.60 | 28.44 |
| OpenAI (open source) | whisper-large-v3 | 18.89 | 10.95 | 12.20 | 37.48 |

## Repository layout

```
transcribe.py              runs ASR systems on the dataset and stores their transcripts in results/<system>/
evaluate.py                scores results/ and writes tables to results/tables/
santral/
  data.py                  downloads the dataset from the Hugging Face Hub (or reads DATA_DIR) and lists the segments
  normalization.py         Turkish text normalization and WER
  providers/               one file per ASR system: model, request parameters and a transcribe() function
results/                   transcripts and run information of every evaluated system
```

## Running a system yourself

```bash
cp .env.example .env              # fill in the keys you need
python transcribe.py deepgram --limit 5   # quick test
python transcribe.py deepgram soniox      # full set
python evaluate.py
```

`transcribe.py` skips segments that are already transcribed, so an interrupted run continues where it stopped.
`results/<system>/run_info.json` records the model, the request parameters and the date of the run.
Commercial APIs change over time, so a new run may not give exactly the same transcripts as the ones in `results/`.

All systems are run under the same conditions: language fixed to Turkish, no custom vocabulary and no prompts.
The APIs receive the 8 kHz WAV files as they are; Whisper needs 16 kHz input, so the audio is resampled for it
(see `santral/providers/whisper.py`).

## Adding a system

Create `santral/providers/<name>.py` with `NAME`, `MODEL`, `PARAMS`, `WORKERS`, `ENV` and a `transcribe(audio_path) -> str`
function (or `transcribe_batch(audio_paths) -> list[str]` for local models), and add the name to
`santral/providers/__init__.py`.

## Citation

If you use the dataset or this code in academic work, please cite:

```bibtex
@article{ucar2026santral,
  title   = {ThinkVoice-Santral: A Turkish Call Center ASR Evaluation Set},
  author  = {U{\c{c}}ar, Bilal Emir and Yavuz, Mert Sefa and {\c{C}}ufalc{\i}, Nur Hazal and Hadimlio{\u{g}}lu, B{\"u}{\c{s}}ra and K{\"o}me{\c{c}}o{\u{g}}lu, Yavuz},
  journal = {arXiv preprint arXiv:2612.36347},
  year    = {2026},
  url     = {https://arxiv.org/abs/2612.36347}
}
```

## License

The code is released under the [MIT License](LICENSE). The dataset is released under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) on the
[Hugging Face Hub](https://huggingface.co/datasets/ThinkVoiceAI/ThinkVoice-Santral).
