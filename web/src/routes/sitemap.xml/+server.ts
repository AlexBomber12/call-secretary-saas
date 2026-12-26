import { origin, home, published } from "../../discovery";
import { languages, pages } from "../../public";
export const prerender = published;
export function GET() {
  const paths = languages.flatMap((lang) => [
    home(lang),
    ...pages.map((doc) => "/" + lang + "/" + doc + ".html"),
  ]);
  return new Response(
    '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
      paths
        .map((path) => "<url><loc>" + origin + path + "</loc></url>")
        .join("\n") +
      "\n</urlset>",
    { headers: { "Content-Type": "application/xml" } },
  );
}
