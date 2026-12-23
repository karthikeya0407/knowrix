import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'

/** Serious and critical accessibility problems on the page (WCAG 2.1 A and AA rules). */
async function accessibilityProblems(page: Page) {
  const result = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
  return result.violations
    .filter((v) => v.impact === 'serious' || v.impact === 'critical')
    .map((v) => `${v.id}: ${v.help} (${v.nodes.map((n) => n.target.join(' ')).slice(0, 3).join(', ')})`)
}

const GUIDE = `# Travel policy

## Booking

Business class tickets need written approval from a director.

## Hotels

Hotel rooms are booked for at most five nights per trip.
`

test.describe.configure({ mode: 'serial' })

test('a visitor signs up, uploads, reads, searches and asks, all accessibly', async ({ page }) => {
  const problems: Record<string, string[]> = {}
  const scan = async (name: string) => {
    problems[name] = await accessibilityProblems(page)
  }

  // The public home page.
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1, name: 'Answers you can check.' })).toBeVisible()
  await scan('home (public)')

  // Registration signs in and opens the documents.
  await page.getByRole('link', { name: 'Create an account' }).first().click()
  await scan('register')
  const email = `e2e-${Date.now()}@example.com`
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(`e2e ${crypto.randomUUID()}`)
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page.getByRole('heading', { name: 'Documents' })).toBeVisible()
  await scan('documents (empty)')

  // Upload, then the worker reads the document.
  await page.getByLabel('Choose documents to upload').setInputFiles({
    name: 'travel-policy.md',
    mimeType: 'text/markdown',
    buffer: Buffer.from(GUIDE),
  })
  await expect(page.getByRole('link', { name: 'Open document' })).toBeVisible()
  await expect(page.getByRole('cell', { name: 'Ready' })).toBeVisible({ timeout: 60_000 })
  await scan('documents (one ready)')

  // The document page shows the text in the documents' voice.
  await page.getByRole('link', { name: 'travel-policy', exact: true }).click()
  await expect(page.getByRole('heading', { level: 3, name: 'Booking' })).toBeVisible()
  await scan('document page')

  // Search finds the passage and highlights the searched word.
  await page.getByRole('link', { name: 'Search', exact: true }).click()
  await page.getByLabel('Words or a question to search for').fill('business class approval')
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  await expect(page.locator('article mark').first()).toBeVisible()
  await scan('search')

  // Asking: without an API key the production stack has no model, and says so plainly.
  await page.getByRole('link', { name: 'Ask', exact: true }).click()
  await page.getByLabel('Your question').fill('Who approves business class tickets?')
  await page.keyboard.press('Enter')
  await expect(
    page.getByRole('alert').or(page.getByRole('list', { name: 'Sources' })),
  ).toBeVisible()
  await scan('ask')

  // A reload keeps the session (HttpOnly cookie), and the signed-in home page works.
  await page.goto('/')
  await expect(page.getByRole('heading', { name: /What would you like to know/ })).toBeVisible()
  await expect(page.getByText('1 document is ready for questions')).toBeVisible()
  await scan('home (signed in)')

  // Signing out ends the session for good.
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Answers you can check.' })).toBeVisible()
  await page.goto('/documents')
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()

  expect(problems).toEqual(Object.fromEntries(Object.keys(problems).map((name) => [name, []])))
})

test('the app works with the keyboard alone', async ({ page }) => {
  await page.goto('/sign-in')
  await page.keyboard.press('Tab')
  await expect(page.getByLabel('Email')).toBeFocused()
  await page.keyboard.press('Tab')
  await expect(page.getByLabel('Password')).toBeFocused()
  await page.keyboard.press('Tab')
  await expect(page.getByRole('button', { name: 'Sign in' })).toBeFocused()
  // The focus outline is visible (2 px, ink).
  const outline = await page.getByRole('button', { name: 'Sign in' }).evaluate((el) => getComputedStyle(el).outlineStyle)
  expect(outline).toBe('solid')
})

test('pages send their security headers', async ({ request }) => {
  const page = await request.get('/')
  expect(page.headers()['content-security-policy']).toContain("default-src 'self'")
  expect(page.headers()['x-frame-options']).toBe('DENY')
  const api = await request.get('/api/v1/health')
  expect(api.headers()['content-security-policy']).toContain("default-src 'none'")
  expect(await api.json()).toMatchObject({ status: 'ok', environment: 'production' })
})
