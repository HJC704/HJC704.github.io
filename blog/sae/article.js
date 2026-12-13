// Switch between recorded renders. None of the pictures are synthesized in the browser.
(() => {
  const byId = id => document.getElementById(id);
  const selected = group => document.querySelector('input[name="' + group + '"]:checked').value;
  const swap = (image, name, description) => {
    image.src = 'img/' + name + '.webp';
    image.alt = description;
  };

  const edits = {
    f15574: [
      'One feature changed',
      'The butterfly spreads its wings. Broad white bands cross the front wings and pale blue shows on the lower right.',
      'I changed one number in the butterfly’s description to match the moth’s.'
    ],
    bio50: [
      'Halfway blend',
      'The wings are angled together, with broken white patches and little visible blue.',
      'I averaged all 768 numbers in the two species descriptions. Look at the gaps between the white patches.'
    ],
    top50: [
      '32 features changed',
      'Dark rounded wings with large separate white markings along the edges.',
      'I moved 32 selected feature weights halfway toward the moth’s values. The white markings are still separate.'
    ],
    mixed: [
      'Mixed name',
      'An orange butterfly with dark outlines and tiny turquoise spots.',
      'I joined the first part of the butterfly’s name to the second part of the moth’s, giving Junonia gratulata.'
    ]
  };

  function changeEdit() {
    const key = selected('edit');
    const [title, description, note] = edits[key];
    byId('edit-title').textContent = title;
    swap(byId('edit-image'), 'wings-862012-' + key, description);
    byId('edit-note').textContent = note;
  }

  const dorsal = {
    keep: [
      ['base', 'Original settings', 'Both pictures use the original weights. Compare the thin white markings near the upper edges.'],
      ['eye_m', '2978 raised', 'Orange rings appear along the lower wings. Large blue patches remain.'],
      ['eye_2m', '2978 doubled', 'The upper markings are now orange and the blue areas have changed shape.']
    ],
    off: [
      ['blue', '7016 turned off', 'The blue patches are still visible with 7016 at zero.'],
      ['both_m', 'Both changed', 'Look for small orange rings near the lower edge and blue still extending up the wings.'],
      ['both_2m', 'Both changed', 'Several orange markings stand out near the edges. The blue remains visible.']
    ]
  };

  function changeDorsal() {
    const [file, title, note] = dorsal[selected('blue')][selected('spots')];
    byId('dorsal-title').textContent = title;
    swap(byId('dorsal-image'), 'dorsal-710028-' + file, note);
    byId('dorsal-note').textContent = note;
  }

  const ground = {
    A: 'A gray and white bird on brown ground, in profile.',
    top3: 'A drastic change in pose and background. A raised wing obscures the underside.',
    embed: 'The original side view with a yellow streak on the throat and a pale lower belly.',
    route: 'A bird with a yellow face and throat and a pale belly in the same setting.'
  };
  const birds = Array.from(document.querySelectorAll('[data-arm]'));
  const branch = Object.fromEntries(birds.map(img => [img.dataset.arm, img.alt]));
  const originalNote = byId('bird-note').textContent;

  function changeBird() {
    const seed = selected('bird');
    const descriptions = seed === '920007' ? branch : ground;
    birds.forEach(img => {
      const arm = img.dataset.arm;
      swap(img, 'bird-' + seed + '-' + arm, descriptions[arm]);
    });
    byId('bird-seed').textContent = seed;
    byId('bird-note').textContent = seed === '920007' ? originalNote :
      'On the ground, the reader counted both traits for the embedding blend and routing. For the three-feature edit it saw no yellow throat and could not assess the belly. A hidden belly tells us very little about its color.';
  }

  for (const [id, update] of [['wings', changeEdit], ['dorsal', changeDorsal], ['warblers', changeBird]]) {
    const controls = byId(id).querySelector('.controls');
    controls.addEventListener('change', update);
    controls.hidden = false;
    window.addEventListener('pageshow', update);
  }
})();
