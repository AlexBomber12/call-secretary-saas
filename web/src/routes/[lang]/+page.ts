import { published } from "../../discovery";
import type { PageLoad } from "./$types";
import { error } from "@sveltejs/kit";
export const ssr = published;
export const prerender = published;
export const trailingSlash = "always";
export const entries = () => [{ lang: "en" }, { lang: "it" }];
export const load: PageLoad = ({ params }) => {
  if (!published || (params.lang !== "en" && params.lang !== "it")) error(404);
  return { lang: params.lang as "it" | "en" };
};
