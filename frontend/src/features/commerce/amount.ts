export function fundingAmount(value: string | string[] | null | undefined) {
  if (typeof value !== "string" || !/^\d{2,4}$/.test(value)) return undefined;
  const amount = Number(value);
  return amount >= 10 && amount <= 1000 ? amount : undefined;
}
