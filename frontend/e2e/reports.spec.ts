import { readFile } from 'node:fs/promises'
import { expect, test, type Locator, type Page } from '@playwright/test'
import { enterAs, openModule } from './helpers'

async function download(page: Page, link: Locator) {
  const [file] = await Promise.all([page.waitForEvent('download'), link.click()])
  expect((await readFile(await file.path())).subarray(0, 5).toString()).toBe('%PDF-')
  return file.suggestedFilename()
}

test('the statistics and an incident are downloaded as PDF', async ({ page }) => {
  await enterAs(page, 'Supervisor')
  await openModule(page, 'Estadísticas')
  await page.getByRole('button', { name: '7 días' }).click()
  expect(await download(page, page.getByRole('link', { name: 'Descargar PDF' }))).toMatch(
    /^informe-[\d-]+-a-[\d-]+\.pdf$/,
  )
  await openModule(page, 'Incidentes')
  await page.getByRole('row').nth(1).click()
  const sheet = page.getByRole('link', { name: 'Descargar ficha en PDF' })
  expect(await download(page, sheet)).toMatch(/^INC-\d{4}-\d{6}\.pdf$/)
})
