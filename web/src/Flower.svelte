<script lang="ts">
  const petals = 10;
</script>

<svg aria-hidden="true" viewBox="0 0 60 60" width="36" height="36">
  {#each Array(petals) as _, i}<ellipse
      fill="currentColor"
      cx="30"
      cy="15"
      rx="7"
      ry="15"
      transform="rotate({(360 / petals) * i} 30 30)"
    />{/each}
  <circle cx="30" cy="30" r="9" fill="#163822" /></svg
>
