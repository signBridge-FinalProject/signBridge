// SB-71: Turkish interface messages for the local Piper service (SB-68 section 4).
const UNREACHABLE = 'Ses servisine ulaşılamıyor.'
const NOT_GENERATED = 'Ses üretilemedi. Lütfen tekrar deneyin.'

export const MESSAGES = {
  service_not_ready: 'Ses servisi henüz hazır değil.',
  model_load_failed: 'Ses modeli yüklenemedi.',
  synthesis_failed: NOT_GENERATED,
  synthesis_timeout: NOT_GENERATED,
  timeout: NOT_GENERATED,
  superseded: NOT_GENERATED,
  text_too_long: 'Metin çok uzun.',
  empty_text: 'Okunacak metin boş.',
  unreachable: UNREACHABLE,
  origin_not_allowed: 'Ses servisi bu adresten gelen isteği kabul etmiyor.',
  invalid_request: 'Ses servisi isteği kabul etmedi.',
  unsupported_media_type: 'Ses servisi isteği kabul etmedi.',
  'bad-response': 'Ses servisinden geçersiz bir yanıt geldi.',
  playback: 'Ses çalınırken bir sorun oluştu.',
  'playback-blocked': 'Tarayıcı sesin çalınmasına izin vermedi. Lütfen yeniden onaylayın.',
}

// An error code that is not listed above still shows a message, so an error is never silent.
export function errorMessage(code) {
  return Object.hasOwn(MESSAGES, code) ? MESSAGES[code] : NOT_GENERATED
}

// Shown before confirmation when /v1/health does not report 'ready'.
export const HEALTH_MESSAGES = {
  loading: MESSAGES.service_not_ready,
  failed: MESSAGES.model_load_failed,
  unreachable: UNREACHABLE,
}
