let context = null

export function beep() {
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext
    if (!Ctx) return
    if (!context) context = new Ctx()
    if (context.state === 'suspended') context.resume()
    ;[0, 0.25, 0.5].forEach((offset) => {
      const oscillator = context.createOscillator()
      const gain = context.createGain()
      oscillator.frequency.value = 880
      gain.gain.value = 0.15
      oscillator.connect(gain)
      gain.connect(context.destination)
      oscillator.start(context.currentTime + offset)
      oscillator.stop(context.currentTime + offset + 0.15)
    })
  } catch {
    context = null
  }
}
