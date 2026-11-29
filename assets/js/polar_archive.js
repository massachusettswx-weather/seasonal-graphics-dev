/* The polar cap's archive: the earlier runs of the same model.
   The owner asked for this on the polar cap only - the seasonal snowfall
   maps do not carry an archive (25 November 2026).

   The charts here are the ones that were drawn and published at the time;
   nothing is redrawn, so an archived run is exactly what the reader saw
   that day.  The daily cycles of the GEFSv12 and the EC46 differ by a day
   of lead, so two of them really are close to each other.

   THE SLIDER (the owner's word, 28 November 2026: "a loop capability so
   users can slide between each run from archive to current").  The picker
   says WHICH run; the slider slides through them - the oldest archived run
   on the left, the CURRENT run on the right, so the slider reads like the
   chart's own time axis - and the play button loops through the lot.

   The whole control is built HERE, in the script, and not in the page:
   the narrow publishers patch the operational site's page in place and
   never rebuild it, so a control that lived in the page's HTML would
   reach the development copy only.  This file is published to both.

   The index is fetched from the site's own path; the cache-buster is the
   stamp on this file, so a new archive is picked up without a rebuild of
   the page. */
(function () {
  var psel = document.getElementById('polarSel');
  var pview = document.getElementById('polarView');
  var img = document.getElementById('polarImg');
  var cap = document.getElementById('polarCap');
  var sel = document.getElementById('polarArchive');
  if (!sel || !img || !psel) { return; }

  var stamp = '';
  var s = document.currentScript;
  if (s && s.src) {
    var m = /[?&]v=([0-9]+)/.exec(s.src);
    if (m) { stamp = m[1]; }
  }

  var ARCHIVE = null;

  /* the slider's own parts, built once and kept */
  var range = null;
  var label = null;
  var play = null;
  var prev = null;
  var next = null;
  var timer = null;
  var idx = 0;

  function modelName(id) {
    /* POLARMODELS is declared with const in the page's own script, so it
       is a script-scoped binding and not a property of window. */
    var reg = (typeof POLARMODELS !== 'undefined') ? POLARMODELS : null;
    var m = reg ? reg[id] : null;
    return m ? m.name : id;
  }

  /* THE RUNS IN THE ORDER THE SLIDER GOES THROUGH THEM: the oldest
     archived run first, the current run last.  The index lists them
     newest first, so it is reversed here - and the current run is added
     at the end, because it is not in the index at all. */
  function ordered() {
    var id = psel.value;
    var runs = (ARCHIVE && ARCHIVE[id]) || [];
    var out = [];
    runs.slice().reverse().forEach(function (r) { out.push(r); });
    out.push({ init: '', label: 'the current run', current: true });
    return out;
  }

  function buildSlider() {
    if (range) { return; }
    var host = sel.parentNode;           /* the .picker div */
    if (!host || !host.parentNode) { return; }
    var box = document.createElement('div');
    box.className = 'slider';
    box.id = 'polarSlider';

    play = document.createElement('button');
    play.className = 'ctrl ghost';
    play.innerHTML = '&#9654;';
    play.title = 'play the runs';
    play.addEventListener('click', togglePlay);

    label = document.createElement('span');
    label.className = 'frameLabel';
    label.id = 'polarRunLabel';

    range = document.createElement('input');
    range.type = 'range';
    range.id = 'polarRunRange';
    range.min = '0';
    range.max = '0';
    range.step = '1';
    range.value = '0';
    range.addEventListener('input', function () {
      stopPlay();
      go(parseInt(range.value, 10));
    });

    prev = document.createElement('button');
    prev.className = 'ctrl ghost';
    prev.innerHTML = '&#8592;';
    prev.title = 'the earlier run';
    prev.addEventListener('click', function () {
      stopPlay();
      go(idx - 1);
    });

    next = document.createElement('button');
    next.className = 'ctrl ghost';
    next.innerHTML = '&#8594;';
    next.title = 'the later run';
    next.addEventListener('click', function () {
      stopPlay();
      go(idx + 1);
    });

    box.appendChild(play);
    box.appendChild(label);
    box.appendChild(range);
    box.appendChild(prev);
    box.appendChild(next);
    host.parentNode.insertBefore(box, host.nextSibling);
  }

  /* the slider's position and its label, from the run it is on */
  function markSlider() {
    if (!range) { return; }
    var list = ordered();
    var item = list[idx] || list[list.length - 1];
    range.max = String(Math.max(0, list.length - 1));
    range.value = String(idx);
    label.textContent = item.current ? 'the current run'
      : ('the ' + item.label + ' run');
    /* nothing to slide through when the model has no archive */
    var live = list.length > 1;
    range.disabled = !live;
    if (prev) { prev.disabled = !live; }
    if (next) { next.disabled = !live; }
    if (play) { play.disabled = !live; }
  }

  /* go to a run by its place in the list; the ends WRAP, so the control
     loops: a step back from the oldest run lands on the current one, and
     a step on from the current run lands on the oldest. */
  function go(i, wrap) {
    var list = ordered();
    if (list.length < 2) { return; }
    if (wrap !== false) {
      if (i < 0) { i = list.length - 1; }
      if (i > list.length - 1) { i = 0; }
    } else {
      if (i < 0) { i = 0; }
      if (i > list.length - 1) { i = list.length - 1; }
    }
    idx = i;
    sel.value = list[idx].init;
    apply();
    markSlider();
  }

  function togglePlay() {
    if (timer) { stopPlay(); return; }
    if (ordered().length < 2) { return; }
    go(idx + 1);
    timer = setInterval(function () {
      if (ordered().length < 2) { stopPlay(); return; }
      go(idx + 1);
    }, 1400);
    if (play) { play.innerHTML = '&#10074;&#10074;'; }
  }

  function stopPlay() {
    if (timer) { clearInterval(timer); timer = null; }
    if (play) { play.innerHTML = '&#9654;'; }
  }

  function fill() {
    var id = psel.value;
    var runs = (ARCHIVE && ARCHIVE[id]) || [];
    sel.innerHTML = '';
    var cur = document.createElement('option');
    cur.value = '';
    cur.textContent = 'the current run';
    sel.appendChild(cur);
    runs.forEach(function (r) {
      var o = document.createElement('option');
      o.value = r.init;
      o.textContent = 'the ' + r.label + ' run';
      sel.appendChild(o);
    });
    sel.disabled = runs.length < 1;
    sel.value = '';
    /* the slider starts on the CURRENT run, which is the last place on
       it - the same run the page opens on. */
    idx = ordered().length - 1;
    if (idx < 0) { idx = 0; }
    buildSlider();
    markSlider();
  }

  /* the chart the reader should be looking at: the archived one if one is
     chosen, otherwise the current run's - the same two files the page
     itself would show, so the view control still works. */
  function apply() {
    var id = psel.value;
    var init = sel.value;
    var wantSector = pview.value === 'sectors';
    if (!init) {
      /* back to the current run: let the page's own code put it back */
      if (typeof renderPolar === 'function') { renderPolar(); }
      return;
    }
    var runs = (ARCHIVE && ARCHIVE[id]) || [];
    var hit = null;
    runs.forEach(function (r) { if (r.init === init) { hit = r; } });
    if (!hit) {
      if (typeof renderPolar === 'function') { renderPolar(); }
      return;
    }
    var src = (wantSector && hit.sectors) ? hit.sectors : hit.cap;
    if (!src) {
      if (typeof renderPolar === 'function') { renderPolar(); }
      return;
    }
    img.src = src;
    img.alt = 'Polar cap geopotential height anomaly';
    cap.textContent = modelName(id) + ' - the ' + hit.label
      + ' run'
      + (wantSector ? ' (by sector)' : ' (whole polar cap)') + '.';
  }

  sel.addEventListener('change', function () {
    stopPlay();
    /* the picker and the slider are the same control in two shapes */
    var list = ordered();
    var i = list.length - 1;
    list.forEach(function (r, n) { if (r.init === sel.value) { i = n; } });
    idx = i;
    markSlider();
    apply();
  });
  pview.addEventListener('change', apply);
  psel.addEventListener('change', function () {
    stopPlay();
    fill();
    if (typeof renderPolar === 'function') { renderPolar(); }
  });

  fetch('assets/polar/archive/index.json'
        + (stamp ? ('?v=' + stamp) : ''))
    .then(function (r) { return r.json(); })
    .then(function (j) {
      ARCHIVE = j || {};
      fill();
    })
    .catch(function () { sel.disabled = true; });
}());
