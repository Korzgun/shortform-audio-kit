# shortform-audio-kit

**[English](README.md) · [Türkçe](README.tr.md)**

Dikey kısa video üretim hatları için sıfır harici bağımlılıklı Python + FFmpeg ses işleme kiti.

## Özellikler

- **Simetrik sessizlik kırpma (`trim_silence`)**: `silenceremove` + `areverse` zinciriyle başlangıç ve bitiş boşluklarını temizler, 85 Hz yüksek geçiren filtre ve hafif konuşma sıkıştırması uygular, 48 kHz stereo standardına getirir.
- **Örneklem doğruluğunda SFX veri yolu (`build_sfx_bus`)**: Ses efekti kliplerini milisaniye hassasiyetinde (`adelay`), klip bazlı kazanç (`volume`) ve süre sınırıyla birleştirir.
- **3 katmanlı yayın miksi (`mix_three_layer`)**: Dış sesi, konuşma girdiğinde otomatik kısılan arka plan müziğini (`sidechaincompress`) ve SFX katmanını tepe sınırlayıcı (`alimiter`) üzerinden harmanlar.
- **SFX klasör indeksleyici (`index_sfx_directory`, `find_sfx`)**: Yerel CC0/telifsiz ses klasörlerini dosya adı token'ları ve isteğe bağlı `ffprobe` süreleriyle özyinelemeli olarak indeksler.

## Gereksinimler

- Python 3.10+
- `PATH` üzerinde `ffmpeg` ve `ffprobe` (veya `ffmpeg_bin` / `ffprobe_bin` ile açık yol verilebilir).

## Hızlı Başlangıç

```python
from shortform_audio_kit import SfxEvent, build_sfx_bus, mix_three_layer, trim_silence

clean_vo = trim_silence("raw_vo.wav", "vo_clean.wav")
sfx_bus = build_sfx_bus(
    [SfxEvent(path="whoosh.wav", at_ms=400, gain_db=-4.0)],
    duration_s=15.0,
    output_path="sfx_bus.wav",
)
result = mix_three_layer(
    bgm_path="bgm.mp3",
    vo_path=clean_vo,
    sfx_bus_path=sfx_bus,
    output_path="master.wav",
    duration_s=15.0,
)
print(result["loudness"])
```

## CLI

```bash
shortform-audio-kit trim raw_vo.wav vo_clean.wav
shortform-audio-kit probe master.wav
shortform-audio-kit index-sfx ./sfx_library --query whoosh
shortform-audio-kit mix --vo vo_clean.wav --bgm bgm.mp3 --duration 15.0 --out master.wav
```

## Testleri Çalıştırma

```bash
python3 -m unittest discover -s tests -v
```
