
    (() => {
      const root = document.getElementById('dj-neon-20261219');
      const heights = [44,7,4,4,4,4,4,14,44,7,4,4,4,4,4,28,44,7,4,4,4,4,4,39,44,7,4,4,4,4,4,44,44,7,4,4,4,4,4,43,44,7,4,4,4,4,4,41,44,7,4,4,4,4,4,39,44,7,4,4,4,4,4,36,44,7,4,4,4,4,4,32,44,7,4,4,4,4,4,28,44,7,4,4,4,4,4,24,44,7,4,4,4,4,4,19,44,7,4,4,4,4,4,14,44,7,4,4,4,4,4,8,44,7,4,4,4,4,4,4,44,7,4,4,4,4,4,4];
      // Picos reales del WAV de verificación, agrupados en 128 segmentos.
      // El único archivo y sus metadatos proceden de verification/exe-runtime.json.
      function wave(empty, local) {
        let content = '<span class="dj-baseline"></span>';
        if (empty) {
          content += '<span class="dj-empty">Sin pista cargada</span>';
        } else {
          const upper = heights.map((height,index) => index*6 + ',' + (48-height));
          const lower = heights.map((height,index) => index*6 + ',' + (48+height)).reverse();
          content += '<svg viewBox="0 0 768 96" preserveAspectRatio="none" role="img" aria-label="Amplitud real de la señal de prueba de ocho segundos"><polygon points="' + upper.concat(lower).join(' ') + '" fill="currentColor"></polygon></svg>';
        }
        return '<div class="dj-wave dj-a' + (local ? ' dj-local-overview' : '') + '">' + content + '</div>';
      }
      function deck(id, empty) {
        const color = id === 'A' ? 'dj-a' : 'dj-b';
        const file = empty ? 'Sin pista cargada' : 'exe-runtime_input.wav';
        const body = '<div class="dj-jog ' + color + '" aria-hidden="true"><div class="dj-center"><strong>' + (empty ? '—' : '120.2') + '</strong>BPM · DECK ' + id + '</div></div>' +
          '<div class="dj-numbers"><span class="dj-tempo">' + (empty ? '—' : '120.2') +
          '</span><span>BPM estimado</span><span class="dj-time">' + (empty ? '00:00' : '00:00 / 00:08') +
          '</span><span>Nota ' + (empty ? '—' : 'A') + ' · Pitch 0.00 st</span></div>' +
          '<div class="dj-pitch-box"><div class="dj-pitch-rail"></div><div class="dj-pitch-caption">PITCH</div></div>';
        return '<section class="dj-deck" aria-label="Deck ' + id + '">' +
          '<div class="dj-track"><span class="dj-deck-id ' + color + '">' + id + '</span><span class="dj-track-title">' + file + '</span></div>' +
          '<div class="dj-track-meta"><span>' + (empty ? 'Arrastrar una pista al deck' : 'Señal de verificación local') + '</span><span>' + (empty ? 'VACÍO' : 'PAUSA') + '</span></div>' +
          wave(empty,true) + '<div class="dj-deck-body">' + body + '</div>' +
          '<div class="dj-controls"><button class="dj-control dj-play-' + id.toLowerCase() + '" type="button" disabled>PLAY</button>' +
          '<button class="dj-control" type="button" disabled>PAUSA</button><button class="dj-control" type="button" disabled>CUE</button><button class="dj-control" type="button" disabled>SYNC</button></div></section>';
      }
      function mixer() {
        const eq = ['AGUDOS','MEDIOS','GRAVES'].map(label =>
          '<div class="dj-knob" aria-hidden="true"></div><span class="dj-eq-label">' + label + '</span><div class="dj-knob" aria-hidden="true"></div>'
        ).join('');
        return '<section class="dj-mixer" aria-label="Mixer central">' +
          '<div class="dj-mixer-head">MIXER A / B</div><div class="dj-eq-grid">' + eq + '</div>' +
          '<div class="dj-volume-row"><div class="dj-volume"></div><div class="dj-zero-meter"></div><span class="dj-eq-label">0 dB<br>EQ<br>−∞<br>salida</span><div class="dj-zero-meter"></div><div class="dj-volume"></div></div>' +
          '<div><div class="dj-cross"></div><div class="dj-cross-label"><span>A</span><span>CROSSFADER</span><span>B</span></div></div></section>';
      }
      function library() {
        return '<section class="dj-library" aria-label="Biblioteca propuesta">' +
          '<aside class="dj-sidebar"><div class="dj-side-label">COLECCIÓN LOCAL</div><div class="dj-side-item dj-side-current">Biblioteca</div><div class="dj-side-item">Carpetas</div><div class="dj-side-item">Listas</div></aside>' +
          '<div class="dj-list"><div class="dj-search-row"><input class="dj-search" aria-label="Búsqueda propuesta" placeholder="Buscar archivo…" disabled><span>1 referencia</span></div>' +
          '<table class="dj-table"><thead><tr><th>Archivo</th><th>BPM</th><th>Duración</th><th class="dj-note-col">Nota</th></tr></thead>' +
          '<tbody><tr class="dj-selected"><td>exe-runtime_input.wav</td><td>120.2</td><td>00:08</td><td class="dj-note-col">A</td></tr></tbody></table>' +
          '<div class="dj-library-note">Referencia de audio local de la verificación anterior.</div></div></section>';
      }
      const shells = Array.from(root.querySelectorAll('.dj-app'));
      shells.forEach(shell => {
        const label = shell.getAttribute('aria-label').replace('Propuesta ','');
        shell.innerHTML = '<header class="dj-chrome"><div class="dj-brand">VIRTUAL<span>IA</span>DJ</div><span class="dj-tag">NEON CONSOLE</span><span class="dj-nav">Propuesta visual</span></header>' +
          '<section class="dj-wave-area" aria-label="Zona compartida de ondas">' +
          '<div class="dj-wave-header"><span>Deck A · amplitud de referencia</span><span>Vista previa pausada · 8 s</span></div>' + wave(false,false) +
          '<div class="dj-wave-header" style="margin-top:5px"><span>Deck B</span><span>Sin datos</span></div>' + wave(true,false) + '</section>' +
          '<div class="dj-workspace">' + deck('A',false) + mixer() + deck('B',true) + '</div>' +
          library() + '<footer class="dj-status"><span>Estudio de distribución · sin reproducción</span><span>Datos: fixture local · 44.1 kHz</span></footer>';
      });
      const design = { accent:'#24e5ff', accentB:'#c87bff', glow:.7, libraryHeight:210 };
      function applyDesign() {
        shells.forEach(shell => {
          shell.style.colorScheme = 'dark';
          shell.style.setProperty('--dj-a',design.accent);
          shell.style.setProperty('--dj-b',design.accentB);
          shell.style.setProperty('--dj-glow',design.glow);
          shell.style.setProperty('--dj-stage-min',(design.libraryHeight + 560) + 'px');
          shell.querySelector('.dj-library').style.minHeight = design.libraryHeight + 'px';
        });
      }
      applyDesign();
      if (globalThis.Tweak) {
        const tweak = new Tweak({container:root,onChange:applyDesign});
        tweak.addColorPicker(design,'accent',{label:'Color del deck A',reference:'--dj-a'});
        tweak.addColorPicker(design,'accentB',{label:'Color del deck B',reference:'--dj-b'});
        tweak.addSlider(design,'glow',{label:'Intensidad del neón',min:.2,max:1,step:.1});
        tweak.addSlider(design,'libraryHeight',{label:'Altura de biblioteca',min:190,max:330,step:10,unit:'px'});
      }
    })();
  