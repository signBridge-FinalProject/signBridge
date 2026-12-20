// Opt-in browser check. Keep both private inputs outside the repository.
const assert = require('node:assert/strict')
const { chromium } = require('playwright')

async function check() {
  const [model, clip] = process.argv.slice(2)
  assert(model && clip, 'Supply the runtime model and a permitted local sign video')
  const browser = await chromium.launch({ channel: 'chrome' })
  try {
    const page = await browser.newPage({ viewport: { width: 390, height: 720 } })
    const button = name => page.getByRole('button', { name, exact: true })
    const label = page.getByText('KAYITLI GİRDİ (RECORDED INPUT)', { exact: true })
    await page.goto('http://127.0.0.1:5178/giris')
    await page.locator('[name=username]').fill(process.env.DEMO_USERNAME)
    await page.locator('[name=password]').fill(process.env.DEMO_PASSWORD)
    await button('Giriş yap').click()
    await page.getByRole('link', { name: /İşaretten sese/ }).first().click()
    await page.locator('input[accept*="json"]').setInputFiles(model)
    await button('Yerel video').click()
    assert.equal(await label.count(), 0)
    await page.locator('input[accept="video/*"]').setInputFiles(clip)
    await button('Başla').waitFor()
    assert(await label.isVisible())
    // Sample in the browser so a busy landmark loop cannot delay the test
    // driver's checks until after a short video has ended.
    const playback = await label.evaluateHandle(el => {
      const video = document.querySelector('video')
      const samples = []
      video.addEventListener('timeupdate', () => {
        if (video.paused) return
        const rect = el.getBoundingClientRect()
        samples.push(el.checkVisibility() && rect.top >= 0 && rect.bottom <= innerHeight)
      })
      return samples
    })
    await button('Başla').click()
    await page.keyboard.press('Escape')
    await page.evaluate(() => window.scrollTo(0, 0))
    assert(await label.evaluate(el => el.getBoundingClientRect().bottom <= innerHeight))
    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight))
    assert(await label.isVisible(), 'Missing recorded input label during playback')
    assert(await label.evaluate(el => {
      const rect = el.getBoundingClientRect()
      return rect.top >= 0 && rect.bottom <= innerHeight && !el.closest('button, [role=button]')
    }), 'Label scrolled off screen or is dismissible')
    const transfer = button('Metne aktar')
    const alert = page.getByRole('alert')
    await transfer.or(alert).first().waitFor()
    const samples = await playback.jsonValue()
    assert(samples.length && samples.every(Boolean), 'Label missing during video playback')
    if (await alert.count()) throw new Error(await alert.first().innerText())
    await transfer.click()
    const original = page.getByText(/^Tanınan işaret: .+/)
    const prediction = await original.innerText()
    assert.match(prediction, /^Tanınan işaret: (Doktor|Hastane|Yardım)$/)
    assert(!await original.evaluate(el => el.isContentEditable))
    assert.equal(await original.locator('input, textarea, [contenteditable=true]').count(), 0)
    const draft = page.getByLabel('Türkçe cümle')
    const word = await draft.inputValue()
    assert.equal(prediction, 'Tanınan işaret: ' + word)
    await draft.fill(word + '.')
    await button('İncele').click()
    await page.getByText(word + '.', { exact: true }).waitFor()
    assert.equal(await original.innerText(), prediction)
    assert(await label.isVisible())
    await button('Kamera').click()
    assert.equal(await label.count(), 0)
    assert.equal(await original.count(), 0)
    console.log('Recorded input passed in Chrome', browser.version(), samples.length, 'playback samples')
  } finally {
    await browser.close()
  }
}

check().catch(error => {
  console.error(error.message)
  process.exitCode = 1
})
