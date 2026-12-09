// SB-59: Turkish interface messages for speech errors.
export const NO_VOICE = 'Bu cihazda kullanılabilir yerel Türkçe ses bulunamadı.'

export const MESSAGES = {
  unsupported: 'Bu tarayıcı sesli okumayı desteklemiyor. Yazdığınız metin korundu.',
  'no-voice': `${NO_VOICE} Yazdığınız metin korundu.`,
  playback: 'Seslendirme sırasında bir sorun oluştu. Yazdığınız metin korundu; isterseniz yeniden deneyebilirsiniz.',
}

// An error code that is not listed above still shows the playback message, so an error is never silent.
export function errorMessage(code) {
  return Object.hasOwn(MESSAGES, code) ? MESSAGES[code] : MESSAGES.playback
}
