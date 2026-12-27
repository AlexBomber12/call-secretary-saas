<script lang="ts">
  import Sheet from "./Sheet.svelte";
  import type { Language } from "./public";
  let { locale, close }: { locale: Language; close: string } = $props();
  const copy = {
    ru: {
      cta: "Хочу попробовать",
      title: "Приглашение",
      email: "Почта",
      need: "Какие звонки нужны?",
      optional: "Необязательно",
      incoming: "Входящие",
      outgoing: "Исходящие",
      both: "И те и другие",
      note: "Храним заявку до 90 дней. Нажимая кнопку, вы принимаете",
      terms: "условия заявки",
      submit: "Прислать приглашение",
      sending: "Отправляем…",
      received: "Заявка принята",
      success: "Напишем, когда появится место. Пока звонки отключены.",
      error: "Не удалось подтвердить отправку. Попробуйте ещё раз.",
      invalid: "Проверьте адрес почты.",
    },
    it: {
      cta: "Vorrei provarlo",
      title: "Invito",
      email: "Email",
      need: "Quali chiamate?",
      optional: "Facoltativo",
      incoming: "In entrata",
      outgoing: "In uscita",
      both: "Entrambe",
      note: "Conserviamo i dati fino a 90 giorni. Cliccando accetti le",
      terms: "condizioni della richiesta",
      submit: "Inviami un invito",
      sending: "Invio…",
      received: "Richiesta ricevuta",
      success:
        "Ti scriveremo quando ci sarà posto. Le chiamate sono disattivate.",
      error: "Invio non confermato. Riprova.",
      invalid: "Controlla l’indirizzo email.",
    },
    en: {
      cta: "I’m interested",
      title: "Invitation",
      email: "Email",
      need: "Which calls?",
      optional: "Optional",
      incoming: "Incoming",
      outgoing: "Outgoing",
      both: "Both",
      note: "We keep your request for up to 90 days. By clicking, you accept the",
      terms: "invitation terms",
      submit: "Email me an invite",
      sending: "Sending…",
      received: "Request received",
      success:
        "We’ll email you when a spot opens. Calls are currently disabled.",
      error: "We couldn’t confirm your request. Please try again.",
      invalid: "Check your email address.",
    },
  };
  let t = $derived(copy[locale]);
  let open = $state(false),
    email = $state(""),
    need = $state("unspecified"),
    sending = $state(false),
    received = $state(false),
    message = $state("");
  let trigger: HTMLButtonElement;
  async function submit(e: SubmitEvent) {
    e.preventDefault();
    if (sending || received) return;
    sending = true;
    message = "";
    try {
      const response = await fetch("/interest", {
        method: "POST",
        credentials: "omit",
        redirect: "error",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: email.trim(),
          need,
          locale,
          consent: true,
        }),
        signal: AbortSignal.timeout(10000),
      });
      if (response.status === 202) {
        received = true;
        email = "";
        need = "unspecified";
      } else message = response.status === 400 ? t.invalid : t.error;
    } catch {
      message = t.error;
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
  onclick={() => (open = true)}>{t.cta}</button
>
{#if open}
  <Sheet
    title={received ? t.received : t.title}
    {close}
    dismiss={() => {
      open = false;
      trigger.focus({ preventScroll: true });
    }}
  >
    {#if received}
      <div role="status" data-received>
        <h2>{t.received}</h2>
        <p>{t.success}</p>
      </div>
    {:else}
      <h2>{t.title}</h2>
      <form onsubmit={submit}>
        <label
          >{t.email}<input
            type="email"
            required
            maxlength="254"
            autocomplete="email"
            bind:value={email}
            disabled={sending}
          /></label
        >
        <label
          >{t.need}<select bind:value={need} disabled={sending}
            >{#each [["unspecified", t.optional], ["in", t.incoming], ["out", t.outgoing], ["both", t.both]] as [s, caption]}<option
                value={s}>{caption}</option
              >{/each}</select
          ></label
        >
        {#if message}<p role="alert">{message}</p>{/if}
        <button type="submit" aria-describedby="invite-note" disabled={sending}
          >{sending ? t.sending : t.submit}</button
        >
        <p id="invite-note">
          {t.note}
          <a
            href="/{locale}/privacy.html#invite"
            target="_blank"
            rel="noopener noreferrer">{t.terms}</a
          >.
        </p>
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
  #invite-note {
    font-size: 13px;
    color: #48584e;
    margin: 0;
    line-height: 1.4;
  }
  form a {
    color: #19462c;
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
