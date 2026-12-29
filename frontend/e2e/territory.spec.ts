import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import { enterAs, openModule } from './helpers'

test.beforeEach(async ({ page }) => {
  await enterAs(page, 'Director de seguridad')
  await openModule(page, 'Administración')
  await page.getByRole('button', { name: 'Territorio' }).click()
  await expect(page.locator('[data-ready=true]')).toBeVisible()
})

test('a sector is drawn, adjusted, trimmed to its neighbours and archived', async ({ page }) => {
  const code = `P${String(Date.now()).slice(-8)}`
  const name = `Sector ${code}`
  const box = await page.getByRole('region', { name: 'Mapa del territorio' }).boundingBox()
  if (!box) throw new Error('The map has no size')
  const at = (x: number, y: number) => [box.x + box.width * x, box.y + box.height * y] as const
  // West of the town, crossing its border.
  const corners = [at(0.05, 0.3), at(0.3, 0.3), at(0.3, 0.45), at(0.05, 0.45)] as const

  await page.getByRole('button', { name: 'Dibujar sector' }).click()
  const form = page.getByRole('form', { name: 'Nuevo sector' })
  await form.getByLabel('Nombre').fill(name)
  await form.getByLabel('Código').fill(code)
  await form.getByRole('button', { name: 'Guardar' }).click()
  await expect(form.getByText('Falta cerrar el borde del sector.')).toBeVisible()
  for (const [x, y] of corners) {
    await page.mouse.click(x, y)
    await page.waitForTimeout(400) // Two quick clicks would be a double click.
  }
  await page.mouse.click(...corners[0])
  await expect(form.getByText(/^Arrastra los puntos/)).toBeVisible()
  await page.mouse.move(...corners[3])
  await page.mouse.down()
  await page.mouse.move(...at(0.08, 0.55), { steps: 5 })
  await page.mouse.up()
  const { violations } = await new AxeBuilder({ page }).exclude('canvas').analyze()
  expect(violations.map((item) => item.id)).toEqual([])
  const request = page.waitForRequest((item) => item.method() === 'POST')
  await form.getByRole('button', { name: 'Guardar' }).click()
  const { boundary } = (await request).postDataJSON() as { boundary: { lat: number }[] }
  expect(boundary).toHaveLength(4)
  expect(boundary[3]?.lat).toBeLessThan(boundary[2]?.lat ?? 0)
  await expect(page.getByText(/^Sector guardado\. Se recortó lo que ya pertenece a /)).toBeVisible()

  await page.getByRole('button', { name: `${name} ${code}` }).click()
  await page.getByRole('button', { name: 'Archivar sector' }).click()
  await expect(page.getByRole('button', { name: `${name} Archivado` })).toBeVisible()
})

test('a place is added, renamed and deleted', async ({ page }) => {
  const name = `Lugar ${Date.now()}`
  await page.getByRole('button', { name: 'Agregar lugar' }).click()
  await page.getByLabel('Nombre').fill(name)
  await page.getByLabel('Tipo').selectOption({ label: 'Educación' })
  await page.getByRole('region', { name: 'Mapa del territorio' }).click()
  await page.getByRole('button', { name: 'Guardar' }).click()
  await page.getByRole('button', { name: `${name} Educación` }).click()
  await page.getByLabel('Nombre').fill(`${name} B`)
  await page.getByRole('button', { name: 'Guardar' }).click()
  await page.getByRole('button', { name: `${name} B Educación` }).click()
  await page.getByRole('button', { name: 'Eliminar lugar' }).click()
  await page.getByRole('button', { name: 'Confirmar eliminación' }).click()
  await expect(page.getByText('Lugar eliminado')).toBeVisible()
  await expect(page.getByRole('button', { name })).toHaveCount(0)
})
