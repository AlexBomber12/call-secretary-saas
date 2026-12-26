<script lang="ts">
  import { cinema, originals } from "./cinema";
  import Sheet from "./Sheet.svelte";
  let { locale, close }: { locale: keyof typeof cinema; close: string } =
    $props();
  let film = $derived(cinema[locale]);
  let selected = $state<number>();
  let i = $derived(selected ?? 0);
  let story = $derived(film.stories[i]);
</script>

{#snippet icon(i: number)}<span class="emblem e{i}"
    >{#if i === 0}<!-- @license lucide-static v1.96.0 - ISC -->
      <svg
        aria-hidden="true"
        class="lucide lucide-calendar-days"
        xmlns="http://www.w3.org/2000/svg"
        width="24"
        height="24"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="2"
        stroke-linecap="round"
        stroke-linejoin="round"
      >
        <path d="M8 2v3" />
        <path d="M16 2v3" />
        <rect x="3" y="3" width="18" height="18" rx="2" />
        <path d="M3 9h18" />
        <path d="M8 13h.01" />
        <path d="M12 13h.01" />
        <path d="M16 13h.01" />
        <path d="M8 17h.01" />
        <path d="M12 17h.01" />
        <path d="M16 17h.01" />
      </svg>
    {:else if i === 1}<!-- @license lucide-static v1.96.0 - ISC -->
      <svg
        aria-hidden="true"
        class="lucide lucide-bike"
        xmlns="http://www.w3.org/2000/svg"
        width="24"
        height="24"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="2"
        stroke-linecap="round"
        stroke-linejoin="round"
      >
        <path
          d="M12 17.5v-2.672a2 2 0 0 0-.586-1.414l-2.006-2.006a.5.5 0 0 1 .053-.754l3.116-2.337a.5.5 0 0 1 .716.123l1.113 1.67a2 2 0 0 0 1.664.89H17"
        />
        <circle cx="16" cy="5" r="1" fill="currentColor" />
        <circle cx="18.5" cy="17.5" r="3.5" />
        <circle cx="5.5" cy="17.5" r="3.5" />
      </svg>
    {:else if i === 2}<!-- @license lucide-static v1.96.0 - ISC -->
      <svg
        aria-hidden="true"
        class="lucide lucide-package"
        xmlns="http://www.w3.org/2000/svg"
        width="24"
        height="24"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="2"
        stroke-linecap="round"
        stroke-linejoin="round"
      >
        <path
          d="M11 21.73a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73z"
        />
        <path d="M12 22V12" />
        <polyline points="3.29 7 12 12 20.71 7" />
        <path d="m7.5 4.27 9 5.15" />
      </svg>
    {/if}</span
  >{/snippet}
<section id="example" class="examples" aria-label={film.examples} tabindex="-1">
  {#each film.stories as story, i}
    <button
      type="button"
      data-story
      class="story"
      aria-haspopup="dialog"
      onclick={() => (selected = i)}
      >{@render icon(i)}<span class="situation">{story[0]}</span
      ><!-- @license lucide-static v1.96.0 - ISC -->
      <svg
        aria-hidden="true"
        class="lucide lucide-arrow-up-right"
        xmlns="http://www.w3.org/2000/svg"
        width="24"
        height="24"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="2"
        stroke-linecap="round"
        stroke-linejoin="round"
      >
        <path d="M7 7h10v10" />
        <path d="M7 17 17 7" />
      </svg>
      <strong>{story[1]}</strong></button
    >
  {/each}
</section>
{#if selected !== undefined}
  <Sheet title={story[0]} {close} dismiss={() => (selected = undefined)}>
    <section class="storyDetail">
      <h3>{@render icon(i)}{story[0]}</h3>
      <div class="chat">
        <small>{i === 2 ? film.incoming : "ChatGPT"}</small>
        <p>{story[2]}</p>
        <small>{i === 2 ? film.message : film.reply}</small>
        <p>{story[3]}</p>
      </div>
      <details>
        <summary>{film.original}</summary>
        <p lang="it">«{originals[i]}»</p>
      </details>
    </section>
  </Sheet>{/if}

<style>
  .story {
    background: transparent;
    cursor: pointer;
    border: none;
    font: inherit;
    color: inherit;
  }
  h3 {
    display: flex;
    align-items: center;
    margin: 0 28px 20px 0;
    gap: 12px;
    line-height: 1.15;
    letter-spacing: -0.04em;
  }
  summary {
    cursor: pointer;
  }
  small,
  summary {
    color: #496450;
  }
  p {
    margin: 5px 0 20px;
  }

  .examples {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    padding: clamp(36px, 4.4vw, 82px) var(--pad);
    background: #fafbf7;
    color: #142118;
    outline: none;
  }
  .story {
    min-width: 0;
    display: grid;
    grid-template-columns: auto 1fr auto;
    grid-template-areas: "icon title arrow" "answer answer answer";
    grid-template-rows: auto 1fr;
    align-items: center;
    text-align: left;
    gap: 22px 14px;
    padding: 4px 3.2vw;
    position: relative;
    border-radius: 0;
  }
  .story:first-child {
    padding-left: 0;
  }
  .story:last-child {
    padding-right: 0;
  }
  .story + .story {
    border-left: 1px solid #d6ddd2;
  }
  .emblem {
    grid-area: icon;
    width: 50px;
    height: 50px;
    display: grid;
    place-items: center;
    flex: none;
    transition: rotate 0.23s;
  }
  .e0 {
    background: #ccf0b5;
    border-radius: 14px;
    color: #164727;
  }
  .e1 {
    background: #dce4ff;
    border-radius: 50%;
    color: #243d86;
  }
  .e2 {
    background: #ffd8ad;
    border-radius: 50% 50% 14px 14px;
    color: #733715;
  }
  .story .situation {
    grid-area: title;
    font-size: clamp(15px, 1.14vw, 21px);
    font-weight: 550;
    line-height: 1.2;
  }
  .story > svg {
    grid-area: arrow;
    color: #536559;
    transition: translate 0.2s;
  }
  .story strong {
    grid-area: answer;
    font-size: clamp(20px, 2.1vw, 43px);
    font-weight: 580;
    line-height: 1.18;
    letter-spacing: -0.05em;
    align-self: start;
    text-wrap: balance;
  }
  .story:hover {
    transform: none;
    color: #256234;
  }
  .story:hover .emblem {
    rotate: -7deg;
  }
  .story:hover > svg {
    translate: 2px -2px;
  }
  .storyDetail h3 {
    font-size: 23px;
  }
  .storyDetail .chat {
    padding-bottom: 0;
  }
  .storyDetail details {
    margin-top: 0;
  }
  .storyDetail .chat p {
    margin-bottom: 14px;
  }
  .storyDetail summary {
    font-size: 14px;
  }
  @media (min-width: 761px) and (max-width: 980px) {
    .story {
      padding: 0 2vw;
      gap: 16px 8px;
    }
    .emblem {
      width: 37px;
      height: 37px;
    }
    .story .situation {
      font-size: 14px;
    }
    .story strong {
      font-size: 18px;
    }
  }
  @media (max-width: 760px) {
    .examples {
      grid-template-columns: 1fr;
      padding: 12px var(--pad);
    }
    .story,
    .story:first-child,
    .story:last-child {
      padding: 23px 0;
      grid-template-areas: "icon title arrow" "icon answer arrow";
      gap: 5px 14px;
      border: 0;
    }
    .story + .story {
      border: 0;
      border-top: 1px solid #d6ddd2;
    }
    .story .situation {
      font-size: 14px;
      color: #536559;
    }
    .story strong {
      font-size: clamp(17px, 4.9vw, 22px);
      letter-spacing: -0.035em;
    }
    .story .emblem {
      width: 44px;
      height: 44px;
    }
    .storyDetail h3 {
      font-size: 21px;
    }
  }
  @media (max-width: 355px) {
    .story,
    .story:first-child,
    .story:last-child {
      gap: 4px 9px;
    }
    .story .emblem {
      width: 37px;
      height: 37px;
    }
    .story .emblem svg {
      width: 22px;
    }
    .story strong {
      font-size: 16px;
    }
  }

  @media (prefers-reduced-motion: reduce) {
    .emblem,
    .story > svg {
      transition: none;
    }
  }
</style>
