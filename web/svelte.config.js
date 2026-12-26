import adapter from "@sveltejs/adapter-static";
export default {
  kit: {
    adapter: adapter({
      fallback:
        process.env.VITE_SERVER_SITE === "1" &&
        process.env.VITE_SERVER_PREP !== "1"
          ? "app.html"
          : "index.html",
    }),
  },
};
