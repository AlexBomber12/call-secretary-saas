<script lang="ts">
  import { languages, pages, publicCopy, support } from "../../../public";
  import { notices } from "../../../notices";
  import type { PageData } from "./$types";
  let { data }: { data: PageData } = $props();
  let lang = $derived(data.lang),
    doc = $derived(data.doc),
    t = $derived(publicCopy[lang]);
</script>

<svelte:head><title>{t[doc]} · Call Secretary</title></svelte:head>
<main {lang}>
  <header>
    <a class="brand" href="/"><span aria-hidden="true"></span>Call Secretary</a>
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
    {#each notices[lang][doc] as block}<h2>{block[0]}</h2>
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
    background: #faf5e9;
    color: #30231d;
    font: 17px/1.6 system-ui;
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
    border-bottom: 1px solid #d8cdbc;
    font-weight: 650;
  }
  footer {
    padding: 24px 0 56px;
    border-top: 1px solid #d8cdbc;
  }
  article {
    margin: clamp(24px, 6vw, 66px) auto;
    max-width: 710px;
  }
  h1,
  h2 {
    font:
      normal clamp(38px, 6vw, 70px)/1.07 Georgia,
      serif;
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
    color: #a32b18;
  }
  .brand {
    display: flex;
    align-items: center;
    gap: 14px;
    letter-spacing: -0.04em;
    font-size: 18px;
  }
  .brand span,
  .brand span:before,
  .brand span:after {
    width: 7px;
    height: 22px;
    border-radius: 20px;
    background: #ca3a20;
  }
  .brand span {
    margin: 0 6px 0 12px;
    position: relative;
    transform: skew(-19deg);
  }
  .brand span:before,
  .brand span:after {
    content: "";
    position: absolute;
    left: -9px;
    top: 5px;
    height: 13px;
  }
  .brand span:after {
    left: 9px;
    top: 2px;
    height: 18px;
  }
  header a {
    text-decoration: none;
  }
  [aria-current] {
    text-decoration: underline;
  }
</style>
