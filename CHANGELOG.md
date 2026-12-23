# Changelog

## 2026-12-23

Two fixes in the text normalization ([#1](https://github.com/ThinkVoiceAI/ThinkVoice-Santral/issues/1)):

- An ASCII capital I at the start of a word ("Iki", "Istiyorum", "Instagram") was always read as the dotless ı.
  It is now read as İ when that reading matches the other side, so words that do start with I ("Işık",
  "Isparta") are unchanged.
- Digits after a scale word ("14 bin 800", "2 bin 847") now continue the same number, as number words do.

Effect on the published results: WER drops by at most about 0.1 points (Speechmatics 15.42 → 15.32,
Deepgram 10.77 → 10.68, ElevenLabs 12.35 → 12.34, Gemini 11.91 → 11.90; the other systems are unchanged to two
decimals). No segment gets more errors, all references normalize as before, and the order of the systems is the
same. The tables in `results/tables/` and the README have been updated.

Thanks to @dorukdumlu for reporting and measuring both issues.
