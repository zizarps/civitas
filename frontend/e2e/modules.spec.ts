import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import { enterAs, openModule } from './helpers'

test('incident filters live in the address and survive a reload', async ({ page }) => {
  await enterAs(page, 'Analista')
  await openModule(page, 'Incidentes')
  await page.getByLabel('Prioridad', { exact: true }).selectOption({ label: 'Alta' })
  await expect(page).toHaveURL(/prioridad=high/)
  await page.reload()
  await expect(page.getByLabel('Prioridad', { exact: true })).toHaveValue('high')
  const rows = page.locator('tbody tr')
  await expect(rows.first()).toBeVisible()
  await expect(rows.filter({ hasNotText: 'Alta' })).toHaveCount(0)
})

test('each role sees only what it may use', async ({ page }) => {
  await enterAs(page, 'Agente municipal')
  await expect(page).toHaveURL(/incidentes/)
  const menu = page.getByRole('navigation', { name: 'Módulos' })
  await expect(menu.getByRole('link', { name: 'Operaciones' })).toHaveCount(0)
  await expect(menu.getByRole('link', { name: 'Administración' })).toHaveCount(0)
  expect((await page.request.get('/api/v1/operations/overview')).status()).toBe(403)
  await page.getByRole('button', { name: 'Cerrar sesión' }).click()
  await expect(page.getByRole('button', { name: 'Auditor', exact: true })).toBeVisible()
  await expect(menu).toHaveCount(0)
  await enterAs(page, 'Auditor')
  await openModule(page, 'Administración')
  await page.getByRole('button', { name: 'Auditoría' }).click()
  await expect(page.locator('tbody tr').first()).toBeVisible()
})

test('each person chooses their notifications, and the demo offers no email', async ({ page }) => {
  await enterAs(page, 'Supervisor')
  const bell = page.getByRole('button', { name: /^Notificaciones/ })
  const closures = page.getByRole('checkbox', { name: 'Cierre de incidentes a mi cargo, aquí' })
  const saved = () =>
    page.waitForResponse((r) => r.url().endsWith('/preferences') && r.request().method() === 'PUT')
  await bell.click()
  await expect(closures).toBeChecked()
  await Promise.all([saved(), closures.click()])
  await page.reload()
  await bell.click()
  await expect(closures).not.toBeChecked()
  await expect(page.getByRole('checkbox', { name: /por correo/ })).toHaveCount(0)
  await Promise.all([saved(), closures.click()])
})

test('a municipality sees its settings, which the demo does not change', async ({ page }) => {
  await enterAs(page, 'Administrador municipal')
  await openModule(page, 'Administración')
  await page.getByRole('button', { name: 'Municipio', exact: true }).click()
  const form = page.getByRole('form', { name: 'Datos del municipio' })
  await expect(form.getByLabel('Nombre')).toHaveValue('Santiago Centro')
  await expect(form.getByLabel('Nombre')).toBeDisabled()
  await expect(form.getByLabel('Zona horaria')).toHaveValue('America/Santiago')
  await expect(form.getByRole('button')).toHaveCount(0)
  const { organization } = await (await page.request.get('/api/v1/auth/me')).json()
  const change = await page.request.patch(`/api/v1/organizations/${organization.id}`, {
    headers: { Origin: new URL(page.url()).origin },
    data: { name: 'Otro nombre' },
  })
  expect(change.status()).toBe(403)
  expect((await page.request.get('/api/v1/organizations')).status()).toBe(403)
})

test('overlapping shifts are refused and a shift can be deleted', async ({ page }) => {
  await enterAs(page, 'Supervisor')
  await openModule(page, 'Turnos')
  // A week far from the seeded ones, so that the test owns it.
  for (let week = 0; week < 6; week++)
    await page.getByRole('button', { name: 'Semana siguiente' }).click()
  const cell = page.getByRole('button', { name: /^Crear turno para Camila Orellana el lun/ })
  const name = /^Editar turno de Camila Orellana, 07:00/
  await cell.focus()
  await cell.press('Enter')
  const dialog = page.getByRole('dialog')
  const starts = await dialog.getByLabel('Inicio').inputValue()
  await dialog.getByRole('button', { name: 'Crear turno' }).click()
  await expect(page.getByRole('button', { name })).toBeVisible()

  await page.getByRole('button', { name: 'Crear turno', exact: true }).click()
  await dialog.getByLabel('Persona').selectOption({ label: 'Camila Orellana' })
  await dialog.getByLabel('Inicio').fill(starts.replace('07:00', '10:00'))
  await dialog.getByLabel('Término').fill(starts.replace('07:00', '18:00'))
  await dialog.getByRole('button', { name: 'Crear turno' }).click()
  await expect(dialog.getByText(/Turno existente: 07:00 a 15:00/)).toBeVisible()
  await dialog.getByRole('button', { name: 'Descartar' }).click()

  await page.getByRole('button', { name }).click()
  await dialog.getByRole('button', { name: 'Eliminar turno' }).click()
  await dialog.getByRole('button', { name: 'Confirmar eliminación' }).click()
  await expect(page.getByRole('button', { name })).toHaveCount(0)
})

test('keyboard shortcuts move between modules', async ({ page }) => {
  await enterAs(page, 'Supervisor')
  await page.keyboard.press('g')
  await page.keyboard.press('r')
  await expect(page).toHaveURL(/recursos/)
  await page.keyboard.press('?')
  await expect(page.getByRole('dialog', { name: 'Atajos de teclado' })).toBeVisible()
  await page.keyboard.press('Escape')
  await page.keyboard.press('n')
  await expect(page.getByRole('dialog', { name: 'Registrar incidente' })).toBeVisible()
})

for (const theme of ['dark', 'light'])
  test(`screens have no detectable accessibility violations (${theme})`, async ({ page }) => {
    test.setTimeout(60_000)
    await page.addInitScript((value) => {
      localStorage.setItem(
        'civitas-preferences',
        JSON.stringify({ state: { theme: value }, version: 1 }),
      )
    }, theme)
    await enterAs(page, 'Administrador municipal')
    for (const name of [
      'Operaciones',
      'Incidentes',
      'Recursos',
      'Turnos',
      'Comunidad',
      'Estadísticas',
      'Administración',
    ]) {
      await openModule(page, name)
      await expect(page.getByRole('heading', { level: 1 })).toHaveText(
        name === 'Operaciones' ? 'Centro de operaciones' : name,
      )
      await expect(page.getByRole('status', { name: 'Cargando' })).toHaveCount(0)
      const { violations } = await new AxeBuilder({ page }).exclude('canvas').analyze()
      expect
        .soft(violations.map((item) => `${name}: ${item.id} ${item.nodes[0]?.html.slice(0, 160)}`))
        .toEqual([])
    }
  })
