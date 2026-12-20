const paths = {
  trophy:'M7 3h10v6a5 5 0 0 1-10 0zM7 5H3v2q0 5 5 5m9-7h4v2q0 5-5 5m-4 2v4m-4 3h8m-6-2h4',
  pulse:'M2 12h5l3-9 4 18 3-9h5',
  star:'m12 2 3.1 6.4 7 1-5.1 5 1.2 7L12 18l-6.2 3.4 1.2-7-5.1-5 7-1z',
  sun:'M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5M17 12a5 5 0 1 0-10 0 5 5 0 1 0 10 0',
  moon:'M21 14A9 9 0 0 1 10 3a9 9 0 1 0 11 11Z',
  help:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M9 9a3 3 0 1 1 5 2.2Q12 12.4 12 14m0 3v.1',
  clock:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 6v6l4 2',
  search:'M17.5 10.5a7 7 0 1 1-14 0 7 7 0 0 1 14 0ZM16 16l5 5',
  filter:'M3 7h4m5 0h9M3 17h9m5 0h4M7 7a2.5 2.5 0 1 1 5 0 2.5 2.5 0 1 1-5 0m5 10a2.5 2.5 0 1 1 5 0 2.5 2.5 0 1 1-5 0',
  download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
  next:'m9 6 6 6-6 6', prev:'m15 6-6 6 6 6', close:'m6 6 12 12M6 18 18 6',
  arrow:'M3 12h18m-6-6 6 6-6 6', back:'M21 12H3m6 6-6-6 6-6',
  trend:'m2 18 7-8 4 4 8-9m-6 0h6v6',
  pullback:'M2 8q2.5-4 5 0t5 0 5 0 5 0M2 15q2.5-4 5 0t5 0 5 0 5 0',
  model:'m2 7 10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
  breakout:'M3 19V9m6 10V5m6 14v-6m6 6V3',
  shield:'m12 2 8 3v6q0 7-8 11-8-4-8-11V5zM8.5 11.5l2.5 2.5 5-5',
  bolt:'M14 2 4 14h7l-1 8 10-12h-7z',
  target:'M21 12a9 9 0 1 1-9-9m4 9a4 4 0 1 1-4-4m0 4 6-6m0 0V3l3-1v4z',
  chart:'M3 3v17h18M7 14l4-5 4 3 6-7',
  diagram:'M9 3h6v5H9zM3 16h6v5H3zm12 0h6v5h-6zM12 8v4m-6 4v-4h12v4',
  data:'M4 5c0-4 16-4 16 0S4 9 4 5v14c0 4 16 4 16 0V5m0 7c0 4-16 4-16 0',
  refresh:'M20 11a8 8 0 1 0-1 5m1-11v6h-6',
  sort:'m8 9 4-4 4 4m-8 6 4 4 4-4', down:'M12 4v16m-6-6 6 6 6-6', up:'M12 20V4m-6 6 6-6 6 6'
}
function icon(name,size=18) {
  return `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name]}"/></svg>`
}

// Faceted medallion with a mirrored laurel branch and engraved numeral.
function medal(n) {
  const id = 'medal'+n
  const [white,light,mid,dark,shadow] = [
    ['#fffce5','#ffe49b','#ffbc45','#ae620a','#6f3509'],
    ['#fff','#edf5ff','#b3c9e4','#697f9f','#334768'],
    ['#fff1db','#ffd1a0','#f4985a','#ac5231','#692e20']
  ][n-1]
  const numbers = [
    'M57 34 68 27H74V63H65V38L57 42Z',
    'M52 39Q52 26 66 26C81 26 84 40 74 49L65 56H79V64H52V58L68 43C76 34 61 29 60 40Z',
    'M52 36Q54 26 66 26C79 26 83 39 74 44C85 48 80 65 66 65Q53 65 51 54L60 53C62 61 77 55 68 49L62 48V42C78 42 68 27 60 37Z'
  ]
  const leaf = `<g id="${id}leaf" fill="url(#${id}rim)">
    <path d="M51 82Q13 73 16 34Q14 72 51 84"/>
    <path d="M17 43Q8 35 15 23Q21 33 17 43M17 52Q5 49 5 34Q15 42 17 52M20 62Q7 60 3 48Q16 53 20 62M27 71Q11 70 8 60Q20 61 27 71M38 78Q23 82 16 71Q31 71 38 78M48 82Q38 89 27 81Q40 78 48 82M18 50Q17 40 25 36Q25 46 18 50M22 62Q17 54 24 47Q27 55 22 62M29 70Q22 62 27 57Q32 64 29 70M39 77Q30 74 33 65Q39 70 39 77"/>
  </g>`
  const gradient = (key, colors,dir) => `<linearGradient id="${id+key}" ${dir}>${colors.map((c,i)=>`<stop offset="${i/(colors.length-1)}" stop-color="${c}"/>`).join('')}</linearGradient>`
  return `<svg class="medal" aria-label="第 ${n} 名" role="img" viewBox="0 0 132 94">
    <defs>
      ${gradient('rim',[mid,white,mid,dark,light,white,mid],'x2="88%" y2="75%"')}
      ${gradient('face',[white,light,mid,dark],'x2="35%" y2="100%"')}
      ${gradient('reverse',[dark,mid,light,white],'x2="75%" y2="100%"')}
      <path id="${id}hex" d="M61 6Q66 3 71 6L97 21Q101 23 101 29V61Q101 66 96 69L71 84Q66 87 61 84L36 69Q31 66 31 61V29Q31 23 35 21Z"/>
      ${leaf}
    </defs>
    <use href="#${id}leaf"/><use href="#${id}leaf" transform="translate(132) scale(-1 1)"/>
    <use href="#${id}hex" y="3" fill="${shadow}" stroke="${dark}" stroke-width="2"/>
    <use href="#${id}hex" fill="url(#${id}rim)" stroke="url(#${id}reverse)" stroke-width="2"/>
    <g transform="translate(66 45) scale(.855) translate(-66 -45)">
      <use href="#${id}hex" fill="url(#${id}face)" stroke="url(#${id}reverse)" stroke-width="4"/>
      <path d="M32 57 96 20Q101 23 101 28V40L35 68Z" fill="white" opacity=".16"/>
    </g>
    <path d="${numbers[n-1]}" fill="${shadow}" stroke="${light}" stroke-width="2" transform="translate(0 2)"/>
    <path d="${numbers[n-1]}" fill="url(#${id}reverse)" stroke="${dark}" stroke-width="1.2"/>
    <path fill="${white}" d="M40 8q1 10 11 10-10 1-11 11-1-10-11-11 10 0 11-10m65 4q0 5 6 6-6 0-6 6-1-6-6-6 5-1 6-6"/>
  </svg>`
}
