<script lang="ts">
  import { languages, type Language, type DocumentName } from "./public";
  import { origin, home } from "./discovery";
  let {
    lang,
    title,
    description,
    doc,
  }: {
    lang: Language;
    title: string;
    description: string;
    doc?: DocumentName;
  } = $props();
  function url(code: Language) {
    return origin + (doc ? "/" + code + "/" + doc + ".html" : home(code));
  }
</script>

<svelte:head>
  <title>{title}</title>
  <meta name="description" content={description} />
  <link rel="canonical" href={url(lang)} />
  {#each languages as code}<link
      rel="alternate"
      hreflang={code}
      href={url(code)}
    />{/each}
  <link rel="alternate" hreflang="x-default" href={url("ru")} />
  <meta property="og:type" content="website" />
  <meta property="og:title" content={title} />
  <meta property="og:description" content={description} />
  <meta property="og:url" content={url(lang)} />
  {#if !doc}
    {@html '<script type="application/ld+json">' +
      JSON.stringify({
        "@context": "https://schema.org",
        "@type": "WebSite",
        name: "hellofor.me",
        inLanguage: lang,
        url: url(lang),
        description,
      }).replaceAll("<", "\\u003c") +
      "</" +
      "script>"}
  {/if}
</svelte:head>
