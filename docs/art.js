const paths = {
  trophy:'M7 3h10v6a5 5 0 0 1-10 0zM7 5H3v2q0 5 5 5m9-7h4v2q0 5-5 5m-4 2v4m-4 3h8m-6-2h4',
  pulse:'M2 12h5l3-9 4 18 3-9h5',
  help:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M9 9a3 3 0 1 1 5 2.2Q12 12.4 12 14m0 3v.1',
  clock:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 6v6l4 2',
  search:'M17.5 10.5a7 7 0 1 1-14 0 7 7 0 0 1 14 0ZM16 16l5 5',
  filter:'M3 7h4m5 0h9M3 17h9m5 0h4M7 7a2.5 2.5 0 1 1 5 0 2.5 2.5 0 1 1-5 0m5 10a2.5 2.5 0 1 1 5 0 2.5 2.5 0 1 1-5 0',
  download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
  close:'m6 6 12 12M6 18 18 6',
  arrow:'M3 12h18m-6-6 6 6-6 6', back:'M21 12H3m6 6-6-6 6-6',
  model:'m2 7 10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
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
