(() => {
  const base = document.currentScript.dataset.places;
  const names = new Intl.DisplayNames(['en'], {type:'region'});
  const normalize = text => text.normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().trim();
  const featured = [
    ['Mumbai','IN','BOM','Bombay'], ['Delhi','IN','DEL','New Delhi'], ['Bengaluru','IN','BLR','Bangalore'],
    ['Hyderabad','IN','HYD'], ['Chennai','IN','MAA','Madras'], ['Kolkata','IN','CCU','Calcutta'],
    ['Goa','IN'], ['Dabolim','IN','GOI','Goa'], ['Mopa','IN','GOX','Goa'], ['Jaipur','IN','JAI'],
    ['Kochi','IN','COK','Cochin'], ['Pune','IN','PNQ'], ['Ahmedabad','IN','AMD'],
    ['Varanasi','IN','VNS'], ['Lucknow','IN','LKO'], ['Srinagar','IN','SXR'],
    ['Singapore','SG','SIN','Changi'], ['Bali','ID'], ['Denpasar','ID','DPS','Bali'],
    ['Ubud','ID'], ['Seminyak','ID'], ['Canggu','ID'], ['Tokyo','JP'], ['Tokyo Haneda','JP','HND'],
    ['Tokyo Narita','JP','NRT'], ['Kyoto','JP'], ['Osaka','JP','KIX'], ['Dubai','AE','DXB'],
    ['London','GB'], ['Paris','FR'], ['Bangkok','TH'], ['Phuket','TH','HKT'], ['New York','US'],
    ['Los Angeles','US','LAX'], ['Sydney','AU','SYD'], ['Rome','IT'], ['Barcelona','ES','BCN']
  ];
  const cache = new Map();
  function load(key) {
    if (!cache.has(key)) {
      cache.set(key, fetch(base + key + '.json').then(r => {
        if (!r.ok) throw Error();
        return r.json();
      }).then(rows => key === 'countries' ? rows.map(code => [names.of(code),code]) :
        rows.map(([name,code,region]) => [name,code,region,normalize(name)]))
        .catch(() => { cache.delete(key); return []; }));
    }
    return cache.get(key);
  }

  async function search(q) {
    const initial = /^[a-z]/.test(q) ? q[0] : 'other';
    const [countries, cities] = await Promise.all([load('countries'),load(initial)]);
    const options = [];
    const seen = new Set();
    function add(city,code,region='',airport='',kind='City') {
      const country = names.of(code);
      const parts = [...new Set([city,region,country].filter(Boolean))];
      const label = parts.join(', ');
      const value = airport ? city+' ('+airport+')'+(city === country ? '' : ', '+country) : label;
      if (seen.has(label) || value.length > 100) return;
      seen.add(label);
      options.push({city,code,value,airport,detail:parts.slice(1).join(', ') || kind});
    }
    const top = featured.filter(([city,code,airport,alias]) =>
      [city,airport,alias].some(x => x && normalize(x).startsWith(q)));
    top.sort((a,b) => Number(b[2]?.toLowerCase()===q)-Number(a[2]?.toLowerCase()===q));
    for (const [city,code,airport] of top) add(city,code,'',airport);
    for (const [country,code] of countries) {
      if (normalize(country).startsWith(q)) add(country,code,'','','Country');
    }
    const matches = cities.filter(([city,code,region,key]) =>
      (key.startsWith(q) || (q.startsWith(key+',') && [region,names.of(code)].some(part => normalize(part).startsWith(q.slice(key.length+1).trim())))) &&
      !top.some(row => row[0] === city && row[1] === code));
    matches.sort((a,b)=>a[0].length-b[0].length);
    for (const [city,code,region] of matches) {
      if (options.length >= 8) break;
      add(city,code,region);
    }
    return options.slice(0,8);
  }

  for (const input of [document.getElementById('origin'),document.getElementById('destination')]) {
    const menu = document.createElement('div');
    menu.id = input.id+'-options';
    menu.className = 'place-options';
    menu.hidden = true;
    menu.setAttribute('role','listbox');
    menu.setAttribute('aria-label',input.id === 'origin' ? 'Departure suggestions' : 'Destination suggestions');

    // Anchor the popup to its field without putting buttons inside the label.
    const wrapper = document.createElement('div');
    wrapper.className = 'place-field';
    const label = input.closest('label');
    label.before(wrapper);
    wrapper.append(label,menu);
    input.autocomplete = 'off';
    input.setAttribute('role','combobox');
    input.setAttribute('aria-autocomplete','list');
    input.setAttribute('aria-controls',menu.id);
    let timer, version=0, active=-1, options=[];
    function close() {
      clearTimeout(timer);
      version++;
      active=-1;
      menu.hidden=true;
      input.removeAttribute('aria-activedescendant');
      input.setAttribute('aria-expanded','false');
    }
    function choose(i) {
      input.value = options[i].value;
      close();
      updateTrip();
      input.focus();
    }
    function suggest() {
      close();
      const q = normalize(input.value);
      if (q.length < 2) return;
      const token = version;
      timer = setTimeout(async()=>{
        const results = await search(q);
        if (token !== version || !results.length || document.activeElement !== input) return;
        options=results;
        menu.replaceChildren();
        results.forEach((place,i)=>{
          const item=document.createElement('div');
          item.id=menu.id+'-'+i;
          item.setAttribute('role','option');
          item.setAttribute('aria-selected','false');
          const flag=document.createElement('span');
          flag.textContent=String.fromCodePoint(...[...place.code].map(c=>127397+c.charCodeAt(0)));
          const name=document.createElement('strong');
          name.textContent=place.city;
          const detail=document.createElement('small');
          detail.textContent=place.detail;
          name.append(detail);
          item.append(flag,name,place.airport || '');
          item.onmousedown=e=>e.preventDefault();
          item.onclick=()=>choose(i);
          menu.append(item);
        });
        menu.hidden=false;
        input.setAttribute('aria-expanded','true');
      },150);
    }
    close();
    input.addEventListener('input',suggest);
    input.addEventListener('blur',close);
    input.addEventListener('click',()=>{if (menu.hidden && input.value) suggest();});
    input.form.addEventListener('reset',close);
    input.addEventListener('keydown',e=>{
      if (e.isComposing) return;
      if (e.key==='Escape') {close();return;}
      if (menu.hidden) return;
      if (e.key==='Enter' && active>=0) {e.preventDefault();choose(active);return;}
      if (!['ArrowUp','ArrowDown'].includes(e.key)) return;
      e.preventDefault();
      active=e.key==='ArrowDown' ? (active+1)%options.length : active<=0 ? options.length-1 : active-1;
      [...menu.children].forEach((item,i)=>item.setAttribute('aria-selected',String(i===active)));
      const selected=menu.children[active];
      input.setAttribute('aria-activedescendant',selected.id);
      selected.scrollIntoView({block:'nearest'});
    });
  }
})();
