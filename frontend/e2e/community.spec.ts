import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import { enterAs, openModule } from './helpers'

test('a request is registered, referred, resolved and rated', async ({ page }) => {
  await enterAs(page, 'Supervisor')
  await openModule(page, 'Comunidad')
  const subject = `Foco apagado ${Date.now()}`
  await page.getByRole('button', { name: 'Registrar solicitud' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Asunto').fill(subject)
  await dialog.getByLabel('Descripción').fill('La esquina queda a oscuras.')
  await dialog.getByLabel('Sector').selectOption({ label: 'Centro Histórico' })
  await dialog.getByRole('button', { name: 'Registrar solicitud' }).click()

  const panel = page.getByRole('article', { name: /^Solicitud SOL-/ })
  await expect(panel.getByRole('heading', { name: subject })).toBeVisible()
  await panel.getByRole('button', { name: 'Derivar', exact: true }).click()
  await panel.getByLabel('Departamento').selectOption({ label: 'Operaciones y alumbrado' })
  await panel.getByRole('button', { name: 'Derivar', exact: true }).click()
  await expect(panel.getByText('Derivada a Operaciones y alumbrado')).toBeVisible()

  await panel.getByRole('button', { name: 'Agregar compromiso' }).click()
  await dialog.getByLabel('Qué se hará').fill('Cambiar el foco')
  await dialog.getByLabel('Responsable').selectOption({ label: 'Operaciones y alumbrado' })
  await dialog.getByLabel('Fecha límite').fill('2020-01-01')
  await dialog.getByRole('button', { name: 'Agregar compromiso' }).click()
  await expect(panel.getByText('Venció el 1 ene 2020')).toBeVisible()
  await panel.getByRole('button', { name: 'Marcar cumplido' }).click()
  await panel.getByRole('button', { name: 'Confirmar' }).click()
  await expect(panel.getByText(/^Cumplido el/)).toBeVisible()

  await panel.getByRole('button', { name: 'Resolver', exact: true }).click()
  await panel.getByLabel('Resultado').fill('Foco cambiado')
  await panel.getByRole('button', { name: 'Resolver', exact: true }).click()
  await panel.getByRole('button', { name: '5', exact: true }).click()
  await expect(panel.getByText('Evaluación: 5 de 5')).toBeVisible()
  await page.reload()
  await expect(panel.getByRole('heading', { name: subject })).toBeVisible()
})

test('a meeting is scheduled and cancelled', async ({ page }) => {
  await enterAs(page, 'Operador de centro de operaciones')
  await openModule(page, 'Comunidad')
  await page.getByRole('button', { name: 'Reuniones y actividades' }).click()
  await page.getByRole('button', { name: 'Agendar reunión' }).click()
  const dialog = page.getByRole('dialog')
  const title = `Reunión de prueba ${Date.now()}`
  await dialog.getByLabel('Título').fill(title)
  await dialog.getByLabel('Lugar').fill('Sede vecinal')
  await dialog.getByLabel('Fecha y hora').fill('2030-05-10T19:00')
  await expect(dialog.getByLabel('Acta')).toHaveCount(0)
  await dialog.getByRole('button', { name: 'Agendar' }).click()
  const row = page.getByRole('listitem').filter({ hasText: title })
  await row.getByRole('button', { name: 'Editar' }).click()
  await dialog.getByLabel('Se canceló').check()
  await dialog.getByRole('button', { name: 'Guardar cambios' }).click()
  await expect(row.getByText('Cancelada.')).toBeVisible()
})

test('a recurring problem leads to its requests, and an auditor cannot change them', async ({
  page,
}) => {
  await enterAs(page, 'Auditor')
  await openModule(page, 'Comunidad')
  await page.getByRole('button', { name: 'Problemas recurrentes' }).click()
  // The previous table stays for an instant, so wait for the one with this column.
  const problems = page
    .getByRole('table')
    .filter({ has: page.getByRole('columnheader', { name: 'Sin resolver' }) })
  const problem = problems.locator('tbody tr').first()
  const total = await problem.getByRole('cell').nth(2).innerText()
  await problem.getByRole('button').click()
  await expect(page).toHaveURL(/tema=/)
  await expect(page.getByRole('button', { name: /^Tema:/ })).toBeVisible()
  // The list also holds older and rejected requests, so it is never shorter.
  const listed = await page.getByText(/^\d+ solicitud(es)?$/).innerText()
  expect(parseInt(listed)).toBeGreaterThanOrEqual(Number(total))
  await page.locator('tbody tr').first().click()
  const panel = page.getByRole('article', { name: /^Solicitud SOL-/ })
  await expect(panel.getByRole('heading', { name: 'Historial' })).toBeVisible()
  await expect(panel.getByRole('button', { name: /Derivar|Resolver|Agregar|Reabrir/ })).toHaveCount(
    0,
  )
  await expect(page.getByRole('button', { name: 'Registrar solicitud' })).toHaveCount(0)
  const created = await page.request.post('/api/v1/community/departments', {
    headers: { Origin: new URL(page.url()).origin },
    data: { name: 'x' },
  })
  expect(created.status()).toBe(403)
})

for (const theme of ['dark', 'light'])
  test(`community sections have no detectable accessibility violations (${theme})`, async ({
    page,
  }) => {
    await page.addInitScript((value) => {
      localStorage.setItem(
        'civitas-preferences',
        JSON.stringify({ state: { theme: value }, version: 1 }),
      )
    }, theme)
    await enterAs(page, 'Supervisor')
    await openModule(page, 'Comunidad')
    await page.locator('tbody tr').first().click()
    const sections = page.getByRole('group', { name: 'Secciones de comunidad' })
    for (const name of [
      'Solicitudes',
      'Problemas recurrentes',
      'Reuniones y actividades',
      /^Compromisos/,
      'Organizaciones',
    ]) {
      await sections.getByRole('button', { name }).click()
      await expect(page.getByRole('status', { name: 'Cargando' })).toHaveCount(0)
      const { violations } = await new AxeBuilder({ page }).analyze()
      expect
        .soft(violations.map((item) => `${name}: ${item.id} ${item.nodes[0]?.html.slice(0, 160)}`))
        .toEqual([])
    }
  })
