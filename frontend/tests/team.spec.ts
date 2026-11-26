import { expect, test, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";

const password = "team browser fixture password";

async function register(page: Page, email: string, name: string) {
  await page.getByLabel("Full name").fill(name);
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/login\?registered=1/);
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
}

test("an invited teammate can switch accounts and open only their assigned project", async ({ page, browser, baseURL }) => {
  test.setTimeout(120000);
  const stamp = randomUUID().slice(0, 8);
  const memberEmail = "guest-" + stamp + "@example.com";
  const api = process.env.SIGNALBASE_TEST_API || "http://localhost:8001/api/v1";
  await page.goto("/register");
  await register(page, "owner-" + stamp + "@example.com", "Team Owner");
  await page.getByRole("region", { name: "Product walkthrough" }).getByRole("button", { name: "Close tour" }).click();

  const user = await (await page.request.get(api + "/auth/me")).json();
  const headers = { Origin: baseURL!, "X-CSRF-Token": user.csrf };
  const organization = await page.request.post(api + "/organizations", { headers, data: { name: "Research team" } });
  expect(organization.status()).toBe(201);
  const { id: orgId } = await organization.json();
  for (const name of ["Visibility project", "Restricted research"]) {
    const created = await page.request.post(api + "/organizations/" + orgId + "/projects", {
      headers, data: { name, brand: name, website: "example.com" },
    });
    expect(created.status()).toBe(201);
  }

  await page.goto("/dashboard/team");
  await page.getByRole("button", { name: "Invite member" }).click();
  const invite = page.getByRole("dialog", { name: "Invite a team member" });
  await expect(invite).toHaveCSS("opacity", "1");
  await expect(invite.locator(".dialog-panel")).toHaveCSS("opacity", "1");
  await invite.getByLabel("Email address").fill(memberEmail);
  await invite.getByLabel("Role", { exact: true }).selectOption("viewer");
  await invite.getByRole("checkbox", { name: "Visibility project" }).check();
  await invite.getByRole("button", { name: "Create invitation" }).click();
  const link = await invite.getByLabel("Invitation link").inputValue();
  await expect(invite.getByRole("button", { name: "Copy invitation link" })).toBeVisible();
  await invite.getByRole("button", { name: "Done", exact: true }).click();
  const pending = page.getByRole("row").filter({ hasText: memberEmail });
  await expect(pending.getByRole("button", { name: "Replace link" })).toBeVisible();

  const guest = await browser.newPage({ baseURL });
  try {
    await guest.goto("/register");
    await register(guest, "wrong-" + stamp + "@example.com", "Other Account");
    await guest.waitForURL(/\/dashboard/);
    await guest.goto(link);
    await expect(guest.getByText("wrong-" + stamp + "@example.com", { exact: true })).toBeVisible();
    await guest.getByRole("button", { name: "Accept invitation" }).click();
    await expect(guest.locator("main").getByRole("alert")).toContainText("belongs to a different email");
    await guest.getByRole("button", { name: "Use a different account" }).click();
    await guest.getByRole("link", { name: "Create an account" }).click();
    await register(guest, memberEmail, "Invited Colleague");
    await guest.getByRole("button", { name: "Accept invitation" }).click();
    await expect(guest).toHaveURL(/\/dashboard\/projects$/);
    await expect(guest.getByRole("heading", { name: "Visibility project" })).toBeVisible();
    await expect(guest.getByRole("heading", { name: "Restricted research" })).toHaveCount(0);
    await expect(guest.getByRole("button", { name: "New project", exact: true })).toHaveCount(0);
    await guest.getByRole("region", { name: "Product walkthrough" }).getByRole("button", { name: "Close tour" }).click();
    const workspace = guest.getByRole("combobox", { name: "Workspace", exact: true });
    await expect(workspace).toHaveValue(orgId);

    await page.reload();
    const member = page.getByRole("row").filter({ hasText: memberEmail });
    await expect(member.getByRole("button", { name: "Assign projects" })).toBeVisible();
    await expect(page.getByText("No pending invitations")).toBeVisible();
    await member.getByRole("button", { name: "Assign projects" }).click();
    const access = page.getByRole("dialog", { name: "Projects for Invited Colleague" });
    await access.getByRole("checkbox", { name: "Visibility project" }).uncheck();
    await access.getByRole("button", { name: "Save project access" }).click();
    await expect(access).toHaveCount(0);
    await guest.reload();
    await expect(guest.getByText("No project access yet")).toBeVisible();
  } finally {
    await guest.close();
  }
});
