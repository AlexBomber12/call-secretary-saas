<script lang="ts">
  import Sheet from "./Sheet.svelte";
  import type { Language } from "./public";
  let { locale, close }: { locale: Language; close: string } = $props();
  const copy = {
    ru: [
      "Хочу попробовать",
      "Запросить приглашение",
      "Доступ открываем постепенно. Пока доступны черновики, звонки отключены.",
      "Электронная почта",
      "Какие звонки вам нужны?",
      "Можно не выбирать",
      "Входящие",
      "Исходящие",
      "И те и другие",
      "Согласен на хранение заявки до 90 дней и письмо о доступе.",
      "Конфиденциальность",
      "Оставить заявку",
      "Отправляем…",
      "Заявка принята",
      "Напишем, когда появится место. Это не подписка.",
      "Не удалось подтвердить отправку. Попробуйте ещё раз.",
      "Проверьте адрес почты.",
    ],
    it: [
      "Vorrei provarlo",
      "Richiedi un invito",
      "Apriamo gli accessi gradualmente. Per ora puoi creare bozze. Le chiamate sono disattivate.",
      "Email",
      "Quali chiamate ti interessano?",
      "Facoltativo",
      "In entrata",
      "In uscita",
      "Entrambe",
      "Acconsento a conservare la richiesta per 90 giorni al massimo e a ricevere un’email per l’accesso.",
      "Privacy",
      "Richiedi invito",
      "Invio…",
      "Richiesta ricevuta",
      "Ti scriveremo quando ci sarà posto. Nessun abbonamento.",
      "Invio non confermato. Riprova.",
      "Controlla l’indirizzo email.",
    ],
    en: [
      "I’m interested",
      "Request an invitation",
      "We’re opening access gradually. You can draft tasks now. Calls are disabled.",
      "Email address",
      "Which calls would you use?",
      "Optional",
      "Incoming",
      "Outgoing",
      "Both",
      "I agree to storing my request for up to 90 days and receiving an email about access.",
      "Privacy",
      "Request invitation",
      "Sending…",
      "Request received",
      "We’ll email you when a spot opens. No subscription.",
      "We couldn’t confirm your request. Please try again.",
      "Check your email address.",
    ],
  };
  let t = $derived(copy[locale]);
  let open = $state(false),
    email = $state(""),
    need = $state("unspecified"),
    consent = $state(false),
    sending = $state(false),
    received = $state(false),
    message = $state("");
  let trigger: HTMLButtonElement;
  async function submit(e: SubmitEvent) {
    e.preventDefault();
    if (!consent || sending || received) return;
    sending = true;
    message = "";
    try {
      const response = await fetch("/interest", {
        method: "POST",
        credentials: "omit",
        redirect: "error",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim(), need, locale, consent }),
        signal: AbortSignal.timeout(10000),
      });
      if (response.status === 202) {
        received = true;
        email = "";
        consent = false;
        need = "unspecified";
      } else message = response.status === 400 ? t[16] : t[15];
    } catch {
      message = t[15];
    } finally {
      sending = false;
    }
  }
</script>

<button
  class="invite"
  type="button"
  aria-haspopup="dialog"
  data-invite
  bind:this={trigger}
  onclick={() => (open = true)}>{t[0]}</button
>
{#if open}
  <Sheet
    title={received ? t[13] : t[1]}
    {close}
    dismiss={() => {
      open = false;
      trigger.focus({ preventScroll: true });
    }}
  >
    {#if received}
      <div role="status" data-received>
        <h2>{t[13]}</h2>
        <p>{t[14]}</p>
      </div>
    {:else}
      <h2>{t[1]}</h2>
      <p>{t[2]}</p>
      <form onsubmit={submit}>
        <label
          >{t[3]}<input
            type="email"
            required
            maxlength="254"
            autocomplete="email"
            bind:value={email}
            disabled={sending}
          /></label
        >
        <label
          >{t[4]}<select bind:value={need} disabled={sending}
            >{#each ["unspecified", "in", "out", "both"] as s, i}<option
                value={s}>{t[5 + i]}</option
              >{/each}</select
          ></label
        >
        <label class="consent"
          ><input
            type="checkbox"
            required
            bind:checked={consent}
            disabled={sending}
          />{t[9]}</label
        >
        <a
          href="/{locale}/privacy.html"
          target="_blank"
          rel="noopener noreferrer">{t[10]}</a
        >
        {#if message}<p role="alert">{message}</p>{/if}
        <button type="submit" disabled={sending}
          >{sending ? t[12] : t[11]}</button
        >
      </form>
    {/if}
  </Sheet>
{/if}

<style>
  button {
    background: #baff98;
    color: #112518;
    cursor: pointer;
    border: none;
    font: inherit;
    font-weight: 600;
    min-height: 48px;
    padding: 12px 21px;
    border-radius: 32px;
  }
  button:hover {
    background: #daffc6;
  }
  button:focus-visible {
    outline: 3px solid white;
    outline-offset: 3px;
    box-shadow: 0 0 0 3px #123923;
  }
  button:disabled {
    cursor: wait;
  }
  form {
    display: grid;
    gap: 14px;
    grid-template-columns: minmax(0, 1fr);
  }
  h2 {
    font:
      600 clamp(23px, 3vw, 28px)/1.16 Onest,
      sans-serif;
    letter-spacing: -0.03em;
    margin: 0 0 10px;
  }
  p {
    font-size: 15px;
    line-height: 1.45;
    margin: 0 0 20px;
  }
  label {
    display: grid;
    gap: 6px;
    font-size: 14px;
    font-weight: 550;
    min-width: 0;
  }
  form input,
  select {
    min-width: 0;
    max-width: 100%;
    font:
      400 16px Onest,
      sans-serif;
    border: 1px solid #728574;
    border-radius: 10px;
    padding: 10px;
    background: white;
    color: #142118;
    min-height: 44px;
  }
  .consent {
    grid-template-columns: 20px auto;
    align-items: start;
    gap: 10px;
    font-weight: 400;
    line-height: 1.4;
  }
  input[type="checkbox"] {
    width: 19px;
    height: 19px;
    margin: 1px 0;
    min-height: 0;
    accent-color: #163822;
  }
  form a {
    font-size: 14px;
    color: #245135;
    width: fit-content;
    text-underline-offset: 3px;
  }
  form button {
    background: #163822;
    color: white;
  }
  form button:hover {
    background: #245c35;
  }
  [role="alert"] {
    color: #902a1b;
    margin: 0;
  }
  @media (max-width: 760px) {
    .invite {
      font-size: 14px;
      padding: 0 16px;
      min-height: 44px;
    }
  }
</style>
