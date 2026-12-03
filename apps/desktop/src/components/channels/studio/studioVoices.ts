import type { ElevenLabsVoiceSettings } from '../channelTypes'

export const DEFAULT_VOICE_SETTINGS: ElevenLabsVoiceSettings = {
  model_id: 'eleven_multilingual_v2',
  stability: 0.38,
  similarity_boost: 0.80,
  style: 0.45,
  speed: 1.05,
  use_speaker_boost: true,
}

export const DEFAULT_VOICES: { voice_id: string; name: string }[] = [
  { voice_id: 'nPczCjzI2devNBz1zQrb', name: 'Brian — Derin & Sinematik Anlatıcı' },
  { voice_id: 'onwK4e9ZLuTAKqWW03F9', name: 'Daniel — Otoriter & Belgesel' },
  { voice_id: 'JBFqnCBsd6RMkjVDRZzb', name: 'George — Karizmatik Hikâye Anlatıcı' },
  { voice_id: 'N2lVS1w4EtoT3dr4eOWO', name: 'Callum — Gerilimli & Gizemli' },
  { voice_id: 'cjVigY5qzO86Huf0OWal', name: 'Eric — Akıcı & Modern Yayıncı' },
  { voice_id: 'TX3LPaxmHKxFdv7VOQHJ', name: 'Liam — Enerjik Genç Shorts' },
  { voice_id: 'CwhRBWXzGAHq8TQ4Fs17', name: 'Roger — Tok & Özgüvenli' },
  { voice_id: 'pqHfZKP75CvOlQylNhV4', name: 'Bill — Belgesel & Tarih/Analiz' },
  { voice_id: 'IKne3meq5aSn9XLyUdCD', name: 'Charlie — Enerjik & Dinamik' },
  { voice_id: 'SAz9YHcvj6GT2YYXdXww', name: 'River — Doğal & Modern Hikâye' },
  { voice_id: 'EXAVITQu4vr4xnSDxMaL', name: 'Sarah — Akıcı & Modern Kadın' },
  { voice_id: 'pNInz6obpgDQGcFmaJgB', name: 'Adam — Klasik Derin Belgesel' },
  { voice_id: 'gemini:Kore:shorts_energetic', name: 'Kore — Gemini Stüdyo TR (Enerjik Shorts)' },
  { voice_id: 'gemini:Charon:documentary_deep', name: 'Charon — Gemini Stüdyo TR (Derin Belgesel)' },
  { voice_id: 'gemini:Puck:news_fast', name: 'Puck — Gemini Stüdyo TR (Hızlı Analiz)' },
  { voice_id: 'gemini:Fenrir:documentary_deep', name: 'Fenrir — Gemini Stüdyo TR (Güçlü Erkek)' },
  { voice_id: 'gemini:Aoede:story_calm', name: 'Aoede — Gemini Stüdyo TR (Sıcak Hikâye)' },
  { voice_id: 'edge:tr-TR-EmelNeural@shorts_energetic', name: 'Emel — Edge Pro TR (Enerjik Shorts)' },
  { voice_id: 'edge:tr-TR-AhmetNeural@documentary_deep', name: 'Ahmet — Edge Pro TR (Derin Belgesel)' },
  { voice_id: 'edge:tr-TR-EmelNeural', name: 'Emel — Ücretsiz Neural TR (Akıcı)' },
  { voice_id: 'edge:tr-TR-AhmetNeural', name: 'Ahmet — Ücretsiz Neural TR (Derin)' },
]
