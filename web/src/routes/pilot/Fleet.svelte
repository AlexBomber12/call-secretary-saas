<script lang="ts">
  import { onMount, tick } from "svelte";
  import { euroPattern, microEuro, cash } from "../../money";
  let { assignment, close }: { assignment: string; close: () => void } =
    $props();
  const charges = {
    connect: "Базовый резерв, €",
    minute: "За начатую минуту SIP, €",
    second: "За секунду голоса, €",
    summary: "За отчёт, €",
  };
  type Cost = keyof typeof charges;
  type Profile = Record<Cost, number> & {
    sip: string;
    live: string;
    report: string;
  };
  type Route = {
    member: string | null;
    assignment: string;
    state: string;
    did: string;
    ingress: string;
    revision: number;
    editable: boolean;
    profile: Profile;
    history: { version: number; at: string; profile: Profile }[];
  };
  type Fleet = {
    members: { email: string; id: string; occupied: boolean }[];
    routes: Route[];
    catalog: {
      sip: Record<string, { ingress: string; registrar: string; port: number }>;
      live: string[];
      report: string[];
    };
  };
  type Review = { profile: Profile; proof: string; hold: number };
  let data = $state<Fleet>(),
    line = $state<Route>(),
    profile = $state<Profile>(),
    operation = $state("configure"),
    retirement = $state(""),
    member = $state(""),
    version = $state(-1),
    cleared = $state(false);
  let waiting = $state(false),
    review = $state<Review>(),
    error = $state(""),
    done = $state(false);
  let heading: HTMLHeadingElement;
  const owner = $derived(data?.members.find((m) => m.id === line?.member));
  const roles = ["sip", "live", "report"] as const;
  const keys = Object.keys(charges) as Cost[];
  const sipName = $derived(
    line?.ingress === "ehiweb"
      ? "Ehiweb · основной"
      : (line?.ingress ?? "SIP") + " · основной",
  );
  const label = (key: string, role = "sip") =>
    key === "default"
      ? role === "sip"
        ? sipName
        : "OpenAI · основной проект"
      : key;
  const money = (x: number) => cash(x, "ru-RU");
  let amounts = $state<Record<Cost, string>>({
    connect: "",
    minute: "",
    second: "",
    summary: "",
  });
  async function request(extra: string, payload?: object) {
    const response = await fetch("/api/v1/admin/fleet" + extra, {
      method: payload ? "POST" : "GET",
      headers: {
        "content-type": "application/json",
        "x-csrf": "1",
        "idempotency-key": crypto.randomUUID(),
      },
      body: payload ? JSON.stringify(payload) : undefined,
      signal: AbortSignal.timeout(7000),
    });
    if (!response.ok) throw new Error(String(response.status));
    return response.json();
  }
  async function load() {
    waiting = true;
    error = "";
    review = undefined;
    retirement = "";
    member = "";
    version = -1;
    operation = "configure";
    cleared = false;
    line = undefined;
    try {
      const snapshot: Fleet = await request("");
      const row = snapshot.routes.find((r) => r.assignment === assignment);
      if (!row) throw new Error();
      data = snapshot;
      line = row;
      profile = { ...row.profile };
      for (const k of keys) amounts[k] = String(row.profile[k] / 1_000_000);
    } catch {
      error = "Линия недоступна. Обновите данные или вернитесь к списку.";
    } finally {
      waiting = false;
    }
  }
  onMount(() => {
    void load();
  });
  async function submit() {
    if (waiting || !line || !line.editable) return;
    waiting = true;
    error = "";
    if (profile && operation === "configure")
      for (const k of keys) profile[k] = microEuro(amounts[k]);
    const action = {
      assignment,
      revision: line.revision,
      operation,
      ...(operation === "configure"
        ? { profile }
        : operation === "retire"
          ? { kind: retirement.split("/")[0], handle: retirement.split("/")[1] }
          : operation === "assign"
            ? { member, cleared }
            : operation === "restore"
              ? { version }
              : {}),
    };
    try {
      if (review) {
        await request("", { ...action, proof: review.proof });
        done = true;
      } else review = await request("/preview", action);
      await tick();
      heading.focus();
    } catch (e) {
      const code = e instanceof Error ? e.message : "";
      error =
        code === "422"
          ? "Проверьте доступы и цены. Резерв на звонок должен быть больше нуля и не превышать 0,20 €."
          : code === "409"
            ? "Данные устарели, ключ ещё используется или настройки не изменились."
            : "Не удалось установить результат. Обновите данные перед новой попыткой.";
      if (review) line.editable = false;
      review = undefined;
    } finally {
      waiting = false;
    }
  }
</script>

<section data-fleet aria-busy={waiting}>
  <div class="top">
    <h2 tabindex="-1" bind:this={heading}>
      {done
        ? "Изменения сохранены"
        : review
          ? "Проверка изменений"
          : (line?.did ?? "Настройка линии")}
    </h2>
    <button type="button" class="link" disabled={waiting} onclick={close}
      >К линии</button
    >
  </div>
  {#if done}
    <p role="status">
      Приём звонков выключен. Для запуска вернитесь к линии и подтвердите
      включение.
    </p>
  {:else if line && data && profile}
    <p class="meta">
      {owner?.email ??
        (line.member ? "Участник отключён" : "Номер в карантине")} · Версия {line.revision}
    </p>
    {#if !line.editable && !error}
      <p>Для изменений отключите приём звонков и дождитесь остановки АТС.</p>
    {/if}
    <form
      onsubmit={(e) => {
        e.preventDefault();
        void submit();
      }}
    >
      {#if !review}
        <fieldset disabled={waiting || !line.editable}>
          <label
            >Действие
            <select
              bind:value={operation}
              onchange={() => {
                error = "";
                cleared = false;
              }}
            >
              <option value="configure">Провайдеры и тарифы</option>
              <option value="retire">Вывести ключ из использования</option>
              {#if line.history.length > 1}<option value="restore"
                  >Вернуть настройки</option
                >{/if}
              {#if line.member}<option value="release">Отвязать номер</option>
              {:else if line.state === "quarantine"}<option value="assign"
                  >Назначить номер</option
                >{/if}
            </select>
          </label>
          {#if operation === "configure"}
            <h3>Подключения</h3>
            <label
              >SIP-аккаунт
              <select bind:value={profile.sip}
                ><option value="default">{sipName}</option>
                {#each Object.entries(data.catalog.sip) as [id, item]}
                  {#if item.ingress === line.ingress}<option value={id}
                      >{id} · {item.registrar}:{item.port}</option
                    >{/if}
                {/each}</select
              ></label
            >
            <div class="grid">
              <label
                >Голос · GPT Live 1.2
                <select bind:value={profile.live}>
                  {#each ["default", ...data.catalog.live] as name}<option
                      value={name}>{label(name, "ai")}</option
                    >{/each}
                </select></label
              >
              <label
                >Отчёт · Astra
                <select bind:value={profile.report}>
                  {#each ["default", ...data.catalog.report] as name}<option
                      value={name}>{label(name, "ai")}</option
                    >{/each}
                </select></label
              >
            </div>
            <p class="note">
              Здесь доступны ключи, подготовленные на сервере. Смена ключа
              действует со следующего запуска линии.
            </p>
            <h3>OpenAI Standard</h3>
            <p class="tariff">
              GPT Live 1.2 · $0,05 за минуту аудио, посекундно.<br />
              Astra 6.3 · $8 за вход и $40 за выход на 1 млн токенов. Чтение кэша
              $0,40, запись на 30 минут $10.
            </p>
            {#if line.ingress === "ehiweb" && profile.sip === "default"}
              <h3>Ehiweb · условия VivaVox Free</h3>
              <p class="tariff">
                Отдельная цена за входящую минуту не указана. После 30 дней
                нужно пополнить счёт. Если исходящие за месяц меньше 2 €, за
                номер списывают 1 €.
              </p>
            {/if}
            <h3>Резерв на звонок</h3>
            <p class="note">
              До 0,20 € на 245 секунд и отчёт. Резерв не списывается. Расходы
              OpenAI считаются отдельно по данным сессии.
            </p>
            <div class="grid">
              {#each keys as key}
                <label
                  >{charges[key]}<input
                    name={key}
                    type="text"
                    pattern={euroPattern}
                    inputmode="decimal"
                    maxlength="11"
                    title="Сумма в евро, до 6 знаков после запятой"
                    required
                    bind:value={amounts[key]}
                  /></label
                >
              {/each}
            </div>
          {:else if operation === "retire"}
            <label
              >Неиспользуемый ключ<select bind:value={retirement} required>
                <option value="">Выберите ключ</option>
                {#each Object.entries(data.catalog.sip) as [name, sip]}
                  {#if sip.ingress === line.ingress && name !== line.profile.sip}
                    <option value={"sip/" + name}>SIP · {name}</option>
                  {/if}
                {/each}
                {#each [...new Set( [...data.catalog.live, ...data.catalog.report] )] as name}
                  {#if !data.routes.some((r) => r.profile.live === name || r.profile.report === name)}
                    <option value={"openai/" + name}>OpenAI · {name}</option>
                  {/if}
                {/each}
              </select></label
            >
            <p class="note">
              Сначала замените ключ на всех линиях. Для полного отзыва удалите
              его у провайдера.
            </p>
          {:else if operation === "release"}
            <p>
              Номер перейдёт в карантин. Отключатся Telegram и доступ ИИ к этому
              кабинету. История останется у владельца.
            </p>
          {:else if operation === "assign"}
            <label
              >Свободный кабинет<select required bind:value={member}
                ><option value="">Выберите участника</option>
                {#each data.members.filter((m) => !m.occupied) as m}<option
                    value={m.id}>{m.email}</option
                  >{/each}</select
              ></label
            >
            <label class="check"
              ><input
                type="checkbox"
                required
                bind:checked={cleared}
              />Проверил, что прежняя переадресация отключена. Номер можно
              выдать заново.</label
            >
          {:else}
            <label
              >Версия настроек<select required bind:value={version}>
                <option value={-1} disabled>Выберите версию</option>
                {#each line.history as h}
                  <option value={h.version}
                    >{h.version} · {new Date(h.at).toLocaleString("ru-RU")} · {label(
                      h.profile.sip,
                    )}</option
                  >
                {/each}
              </select></label
            >
            <p>
              Восстановятся только подключения и тариф. Владелец и история
              сохранятся.
            </p>
          {/if}
        </fieldset>
      {:else}
        <p>{line.did}</p>
        {#if operation === "retire"}
          <p>
            Отключить <strong>{retirement}</strong> для всех линий? Вернуть его из
            истории будет нельзя.
          </p>
        {:else if operation === "release"}<p>
            Отвязать номер и отключить Telegram и доступ ИИ?
          </p>
        {:else}
          {#if operation === "assign"}<p>
              Новый владелец · {data.members.find((m) => m.id === member)
                ?.email}
            </p>{/if}
          <dl>
            {#each roles as k, i}
              <dt>{["SIP", "OpenAI · голос", "OpenAI · отчёт"][i]}</dt>
              <dd>
                {#if line.profile[k] !== review.profile[k]}<s
                    >{label(line.profile[k], k)}</s
                  > →
                {/if}{label(review.profile[k], k)}
              </dd>
            {/each}
            {#each keys as k}
              <dt>{charges[k]}</dt>
              <dd>
                {#if line.profile[k] !== review.profile[k]}<s
                    >{money(line.profile[k])}</s
                  > →
                {/if}{money(review.profile[k])}
              </dd>
            {/each}
          </dl>
          <p class="total">
            Резерв на звонок <strong>{money(review.hold)}</strong>
          </p>
          <p class="note">
            Расчёт на 245 секунд и один отчёт. Фактические суммы сверяются со
            счетами провайдеров.
          </p>
        {/if}
      {/if}
      {#if line.editable}
        <div class="actions">
          <button
            type="submit"
            disabled={waiting || (operation === "restore" && version < 0)}
            >{review ? "Применить изменения" : "Проверить изменения"}</button
          >
          {#if review}<button
              type="button"
              disabled={waiting}
              class="link"
              onclick={() => (review = undefined)}>Назад</button
            >{/if}
        </div>
      {/if}
    </form>
  {:else if waiting}<p role="status">Загружаем настройки…</p>
  {/if}
  {#if error}<p role="alert">{error}</p>
    <button disabled={waiting} class="link" onclick={load}
      >Обновить данные</button
    >{/if}
</section>

<style>
  section {
    border-top: 5px solid #195734;
    background: white;
    padding: clamp(16px, 4vw, 36px);
    overflow-wrap: anywhere;
  }
  h2,
  h3,
  p {
    margin: 0;
  }
  h2 {
    font-size: clamp(1.15rem, 4vw, 1.52rem);
    letter-spacing: -0.03em;
    line-height: 1.2;
    font-variant-numeric: tabular-nums;
  }
  h3 {
    margin: 1.25rem 0 0.4rem;
    font-size: 1.08rem;
  }
  .top,
  .total,
  .actions {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 0.45rem;
  }
  .meta,
  .note,
  s {
    color: #516556;
    font-size: 0.92rem;
  }
  .meta {
    margin: 0.25rem 0 1.1rem;
  }
  .note {
    margin: 0.6rem 0;
  }
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 230px), 1fr));
    gap: 0.15rem 1rem;
  }
  .tariff {
    line-height: 1.55;
    font-variant-numeric: tabular-nums;
  }
  fieldset {
    margin: 0;
    padding: 0;
    border: 0;
    min-width: 0;
  }
  label {
    display: block;
    font-size: 0.94rem;
    margin: 0.5rem 0;
    min-width: 0;
  }
  select,
  input {
    display: block;
    min-width: 0;
    width: 100%;
    margin-top: 0.25rem;
    padding: 0.65rem;
    box-sizing: border-box;
    font: inherit;
    font-size: 1rem;
    color: inherit;
    background: #f8faf7;
    border: 1px solid #748777;
    border-radius: 0.3rem;
  }
  .check {
    display: flex;
    align-items: start;
    gap: 0.7rem;
  }
  .check input {
    width: 1.3rem;
    flex: none;
    height: 1.3rem;
    accent-color: #195734;
  }
  button {
    border: 0;
    border-radius: 2rem;
    color: white;
    background: #163622;
    padding: 0.8rem 1.2rem;
    font: inherit;
    cursor: pointer;
  }
  button.link {
    background: transparent;
    color: #195734;
    padding: 0.6rem 0;
    text-decoration: underline;
    text-underline-offset: 0.2em;
  }
  :focus-visible {
    outline: 3px solid #3c734e;
    outline-offset: 3px;
  }
  button:disabled {
    opacity: 0.55;
    cursor: default;
  }
  dl {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1.35fr);
    font-size: 0.94rem;
    font-variant-numeric: tabular-nums;
  }
  dd,
  dt {
    border-top: 1px solid #d5e0d4;
    margin: 0;
    padding: 0.6rem 0;
  }
  dd {
    text-align: right;
  }
  .total {
    background: #e2f4dc;
    padding: 0.85rem;
  }
  .actions {
    margin-top: 1.3rem;
  }
  [role="alert"] {
    color: #922f19;
    margin-top: 1rem;
  }
  @media (max-width: 480px) {
    dd s {
      display: block;
    }
  }
</style>
