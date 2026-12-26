export const prerender = true;
export function GET() {
  const petals = Array.from(
    { length: 10 },
    (_, i) =>
      '<ellipse cx="30" cy="15" rx="7" ry="15" transform="rotate(' +
      i * 36 +
      ' 30 30)"/>',
  ).join("");
  return new Response(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 60 60" fill="#52b26a">' +
      petals +
      '<circle cx="30" cy="30" r="9" fill="#163822"/></svg>',
    { headers: { "Content-Type": "image/svg+xml" } },
  );
}
