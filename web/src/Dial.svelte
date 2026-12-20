<script lang="ts">
  const holes = Array.from({ length: 10 }, (_, i) => i * 31 - 57);
</script>

<svg viewBox="0 0 220 132" fill="none" aria-hidden="true">
  <ellipse cx="111" cy="117" rx="93" ry="7" fill="#411906" opacity=".16" />
  <g transform="rotate(-8 105 65)">
    <path
      d="M66 31H148L176 95Q182 116 165 116H48Q30 116 37 96Z"
      fill="#8e2416"
    />
    <path
      d="M64 28H146L172 94Q177 106 164 106H46Q31 106 38 93Z"
      fill="#da4526"
    />
    <path
      d="M157 47C210 41 180 72 201 78Q222 89 206 96Q194 100 195 88T209 100T199 114Q185 115 189 104T202 119"
      stroke="#812114"
      stroke-width="5"
      stroke-linecap="round"
    />
    <path
      d="M28 34Q33 5 105 5T184 34V51Q164 60 136 50L134 33Q104 26 78 33L75 50Q49 60 28 51Z"
      fill="#922617"
    />
    <path
      d="M28 30Q36 3 105 3T184 30V43Q164 52 136 42L134 26Q104 20 78 26L75 42Q49 52 28 43Z"
      fill="#f25732"
    />
    <path
      d="M47 22Q76 5 139 13"
      stroke="#ffc28a"
      stroke-width="3"
      stroke-linecap="round"
    />
    <g transform="translate(105 69) scale(1 .87)">
      <circle r="36" fill="#972114" /><circle r="33" fill="#ffdf9f" />
      {#each holes as angle}<circle
          r="5"
          cy="-25"
          transform={"rotate(" + angle + ")"}
          fill="#422419"
        />{/each}
      <circle r="16" fill="#c93417" /><path
        d="M19 -5L33 -11"
        stroke="#c93417"
        stroke-width="4"
      />
    </g></g
  >
</svg>

<style>
  svg {
    width: clamp(110px, 16vw, 196px);
    flex-shrink: 0;
    max-width: 32%;
    transition: transform 0.35s;
  }
  @media (prefers-reduced-motion: no-preference) {
    svg:hover {
      transform: rotate(5deg);
    }
  }
</style>
