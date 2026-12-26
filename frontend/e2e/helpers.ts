import { expect, type Page } from '@playwright/test'

export async function enterAs(page: Page, role: string) {
  await page.goto('/')
  await page.getByRole('button', { name: role, exact: true }).click()
  await expect(page.getByRole('navigation', { name: 'Módulos' })).toBeVisible()
}

export const openModule = (page: Page, name: string) =>
  page.getByRole('navigation', { name: 'Módulos' }).getByRole('link', { name }).click()
