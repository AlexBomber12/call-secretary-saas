// Service payloads are always integer millionths; never round a form value.
export const euroPattern = "[0-9]{1,4}([.,][0-9]{1,6})?";
export function microEuro(value: string) {
  if (!new RegExp("^" + euroPattern + "$").test(value)) return -1;
  const [whole, fraction = ""] = value.split(/[.,]/);
  return Number(whole) * 1_000_000 + Number(fraction.padEnd(6, "0"));
}
export function cash(value: number, locale: string, currency = "EUR") {
  return (value / 1_000_000).toLocaleString(locale, {
    style: "currency",
    currency,
    maximumFractionDigits: 6,
  });
}
