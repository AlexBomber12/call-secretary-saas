<script lang="ts">
  import Discovery from "../../../Discovery.svelte";
  import { published, home } from "../../../discovery";
  import "../../../type.css";
  import Flower from "../../../Flower.svelte";
  import { languages, pages, publicCopy, support } from "../../../public";
  import { notices } from "../../../notices";
  import type { PageData } from "./$types";
  let { data }: { data: PageData } = $props();
  let lang = $derived(data.lang),
    doc = $derived(data.doc),
    t = $derived(publicCopy[lang]);
</script>

{#if published}<Discovery
    {lang}
    {doc}
    title={t[doc] + " · hellofor.me"}
    description={notices[lang][doc][0][1]}
  />{/if}<svelte:head
  >{#if !published}<title>{t[doc]} · hellofor.me</title>{/if}</svelte:head
>
<main {lang}>
  <header>
    <a class="brand" href={published ? home(lang) : "/"}
      ><Flower />hellofor.me</a
    >
    <nav>
      {#each languages as code}<a
          lang={code}
          aria-current={code === lang ? "page" : undefined}
          href="/{code}/{doc}.html">{code.toUpperCase()}</a
        >{/each}
    </nav>
  </header>
  <article>
    <small>{t.version}</small>
    <h1>{t[doc]}</h1>
    <a class="email" href="mailto:{support}">{support} ↗</a>
    {#each notices[lang][doc] as block, i}<h2
        id={doc === "privacy" && i === 1 ? "invite" : undefined}
      >
        {block[0]}
      </h2>
      <p>{block[1]}</p>{/each}
    {#if doc === "privacy"}<a href="https://www.garanteprivacy.it/"
        >Garante per la protezione dei dati personali ↗</a
      >{/if}
  </article>
  <footer>
    {#each pages as slug}<a
        href="/{lang}/{slug}.html"
        aria-current={doc === slug ? "page" : undefined}>{t[slug]}</a
      >{/each}
  </footer>
</main>

<style>
  :global(body) {
    margin: 0;
    background: #f8faf7;
    color: #142118;
    font:
      17px/1.6 Onest,
      system-ui;
  }
  main {
    width: min(90%, 880px);
    margin: auto;
    overflow-wrap: anywhere;
  }
  header,
  footer,
  nav {
    display: flex;
    flex-wrap: wrap;
    gap: 12px 20px;
    align-items: center;
    font-size: 15px;
  }
  header {
    justify-content: space-between;
    padding: 24px 0;
    border-bottom: 1px solid #dce4dc;
    font-weight: 650;
  }
  footer {
    padding: 24px 0 56px;
    border-top: 1px solid #dce4dc;
  }
  article {
    margin: clamp(24px, 6vw, 66px) auto;
    max-width: 710px;
  }
  h1,
  h2 {
    font:
      normal clamp(38px, 6vw, 70px)/1.07 Onest,
      system-ui;
    letter-spacing: -0.04em;
    margin: 12px 0 18px;
  }
  h2 {
    font-size: clamp(25px, 4vw, 34px);
    margin-top: 38px;
  }
  p {
    margin-top: 8px;
  }
  a {
    color: inherit;
    text-underline-offset: 5px;
  }
  small,
  .email,
  a:hover,
  [aria-current] {
    color: #195734;
  }
  .brand {
    display: flex;
    align-items: center;
    gap: 14px;
    letter-spacing: -0.04em;
    font-size: 18px;
  }
  .brand :global(svg) {
    color: #65b16c;
  }
  header a {
    text-decoration: none;
  }
  [aria-current] {
    text-decoration: underline;
  }
</style>
