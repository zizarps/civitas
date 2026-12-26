import { expect, test } from '@playwright/test'
import { enterAs } from './helpers'

test('an incident is registered, dispatched and closed, and others see it live', async ({
  page,
  browser,
}) => {
  test.setTimeout(60_000)
  const marker = `Prueba automática ${Date.now()}`
  await enterAs(page, 'Operador de centro de operaciones')
  await expect(page.locator('[data-ready=true]')).toBeVisible()
  await expect(page.getByText('En vivo')).toBeVisible()

  const other = await (await browser.newContext()).newPage()
  await enterAs(other, 'Supervisor')
  await expect(other.getByText('En vivo')).toBeVisible()

  await page.getByRole('button', { name: 'Registrar incidente' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Categoría', { exact: true }).selectOption({ label: 'Tránsito' })
  await dialog.getByLabel('Prioridad').selectOption({ label: 'Crítica' })
  await dialog.getByLabel('Descripción').fill(marker)
  await dialog.getByRole('button', { name: 'Registrar incidente' }).click()
  await expect(dialog.getByRole('status')).toContainText('Haz clic en el mapa')
  await expect(dialog.locator('[data-ready=true]')).toBeVisible()
  await dialog.getByRole('region', { name: 'Mapa para marcar la ubicación' }).click()
  await expect(dialog.getByRole('status')).toContainText('Marcada en')
  await dialog.getByRole('button', { name: 'Registrar incidente' }).click()

  const panel = page.getByRole('article')
  await expect(panel.getByText(marker)).toBeVisible()
  const code = /INC-\d{4}-\d+/.exec(await panel.innerText())?.[0] ?? ''
  await expect(other.getByLabel('Actividad y unidades').getByText(code).first()).toBeVisible()

  await panel.getByRole('button', { name: 'Asignar unidad' }).click()
  // The simulator shares the units and may take one first. The API refuses it and a retry works.
  await expect(async () => {
    if (await dialog.isHidden()) return // The previous try worked, only late.
    await dialog.getByRole('radio').first().check({ timeout: 1_000 })
    await dialog.getByRole('button', { name: /^Asignar / }).click({ timeout: 1_000 })
    await expect(dialog).toBeHidden({ timeout: 2_000 })
  }).toPass({ timeout: 15_000 })
  await expect(panel.getByRole('button', { name: 'Liberar' })).toBeVisible()

  await panel.getByRole('button', { name: 'Cancelar incidente' }).click()
  await page.getByRole('dialog').getByLabel('Motivo').fill('Fin de la prueba')
  // Its progress also changes the incident's version, with the same outcome.
  await expect(async () => {
    if (await dialog.isHidden()) return // The previous try worked, only late.
    await dialog.getByRole('button', { name: 'Cancelar incidente' }).click({ timeout: 1_000 })
    await expect(dialog).toBeHidden({ timeout: 2_000 })
  }).toPass({ timeout: 15_000 })
  await expect(panel.getByText('Fin de la prueba').first()).toBeVisible()
  await expect(panel.getByRole('button', { name: 'Liberar' })).toBeHidden()
  await other.context().close()
})

test('theme, layers and measuring work on the map', async ({ page }) => {
  await enterAs(page, 'Supervisor')
  const map = page.locator('[data-ready=true]')
  await expect(map).toBeVisible()
  await page.getByRole('button', { name: 'Medir distancia' }).click()
  await map.click({ position: { x: 200, y: 300 } })
  await map.click({ position: { x: 400, y: 400 } })
  await expect(page.getByText(/Distancia: .* k?m/)).toBeVisible()
  await page.getByRole('button', { name: 'Capas del mapa' }).click()
  const density = page.waitForResponse((response) => response.url().includes('/geo/density'))
  await page.getByLabel('Densidad histórica').check()
  expect((await density).ok()).toBe(true)
  await page.getByRole('button', { name: 'Usar tema claro' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
})
