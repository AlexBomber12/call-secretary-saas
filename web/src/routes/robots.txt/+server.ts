import { origin, published } from "../../discovery";
export const prerender = true;
export function GET() {
  return new Response(
    published
      ? [
          "User-agent: *",
          "Allow: /",
          "Disallow: /api/",
          "Disallow: /admin",
          "Disallow: /pilot",
          "Disallow: /login",
          "Disallow: /app.html",
          "",
          "Sitemap: " + origin + "/sitemap.xml",
          "",
        ].join("\n")
      : "User-agent: *\nDisallow: /\n",
    { headers: { "Content-Type": "text/plain; charset=utf-8" } },
  );
}
