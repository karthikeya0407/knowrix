import { expect, test } from '@playwright/test'

const OUT = '../docs/images'

const TRAVEL = `# Travel policy

## Booking

Economy tickets are booked by the travel desk at least ten days before departure. Business class tickets need written approval from a director.

## Hotels

Hotel rooms are booked for at most five nights per trip. Longer stays need approval from the finance team.

## Expenses

Meals are reimbursed up to 60 euros per day with receipts. Taxis are reimbursed when no public transport is available.
`
const LEAVE = `# Leave policy

## Holidays

Every employee receives 25 days of paid holiday each year. Up to five unused days can be carried over to the next year.

## Sick leave

Employees who are ill must tell their manager before ten in the morning. A doctor's note is needed after three days.

## Travel during leave

Business trips are never booked during approved holiday.
`

test('README screenshots', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  // The hero's preview cards rise into place: wait for the entrance animations (the
  // backdrop's slow drift never ends, so only finite ones count).
  await page.evaluate(() =>
    Promise.all(
      document
        .getAnimations()
        .filter((a) => a.effect?.getTiming().iterations !== Infinity)
        .map((a) => a.finished),
    ),
  )
  await page.screenshot({ path: `${OUT}/home-public.png` })

  await page.goto('/register')
  await page.getByLabel('Name').fill('Ada Lovelace')
  await page.getByLabel('Email').fill(`screens-${Date.now()}@example.com`)
  await page.getByLabel('Password').fill(`screens ${crypto.randomUUID()}`)
  // An invite-only server (KNOWRIX_REGISTRATION_INVITE_CODE) needs its code to sign up.
  if (process.env.E2E_INVITE_CODE) await page.getByLabel('Invite code').fill(process.env.E2E_INVITE_CODE)
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page.getByRole('heading', { name: 'Documents' })).toBeVisible()
  await page.getByLabel('Choose documents to upload').setInputFiles([
    { name: 'travel-policy.md', mimeType: 'text/markdown', buffer: Buffer.from(TRAVEL) },
    { name: 'leave-policy.md', mimeType: 'text/markdown', buffer: Buffer.from(LEAVE) },
  ])
  await expect(page.getByRole('cell', { name: 'Ready' })).toHaveCount(2, { timeout: 60_000 })
  await page.getByRole('button', { name: 'Clear finished uploads' }).click()
  await page.screenshot({ path: `${OUT}/documents.png` })

  await page.getByRole('link', { name: 'travel-policy', exact: true }).click()
  await expect(page.getByRole('heading', { level: 3, name: 'Booking' })).toBeVisible()
  await page.screenshot({ path: `${OUT}/document.png` })

  await page.goto('/search?q=business%20trips%20approval&view=compare')
  await expect(page.getByRole('region', { name: 'Best match' }).locator('article').first()).toBeVisible()
  await page.getByRole('region', { name: 'Best match' }).locator('article').first().hover()
  await page.screenshot({ path: `${OUT}/search-compare.png` })

  await page.goto('/ask')
  await page.getByLabel('Your question').fill('How many weeks of parental leave do we get?')
  await page.keyboard.press('Enter')
  await expect(page.getByText('Not found in your documents')).toBeVisible()
  await page.screenshot({ path: `${OUT}/ask-not-found.png` })

  await page.goto('/')
  await expect(page.getByText(/documents are ready for questions/)).toBeVisible()
  await page.screenshot({ path: `${OUT}/home-signed-in.png` })
})
