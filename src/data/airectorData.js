export const REMIX_PROMPTS = [
  'A lone detective dog in a trench coat chases a neon-lit motorcycle thief through rainy midnight streets.',
  'In a rain-slicked neon district, Detective Aria tracks a rogue data courier across glowing rooftops before uncovering a conspiracy inside the central tower.',
  'A tiny brass clockwork robot discovers a forgotten star-map inside an attic workshop and builds a paper-wing glider to reach the floating lighthouse.',
  'A lone samurai pauses on a lantern-lit wooden bridge as sakura petals drift over a crimson dusk river toward a distant mountain torii.',
]

export const FLASH_SURPRISE_SEEDS = [
  'A tiny brass clockwork robot discovers a forgotten star-map inside an attic workshop and builds a paper-wing glider to reach the floating lighthouse.',
  'An orange tabby courier in a cyber-neon alley decodes a holographic message pointing to a hidden rooftop sanctuary above the rain.',
  'A young sky-rider and an emerald dragon weave through sunlit floating archipelagos to deliver an ancient storm-crystal before dusk.',
]

export const INITIAL_FILMS = [
  {
    id: 'neon-rain-detective',
    title: 'Neon Rain Detective',
    style: 'Cinematic',
    mode: 'Text to Video',
    duration: '10:00',
    status: 'Unlocked',
    date: 'Nov 28, 2026',
    thumbnail: '/images/neon-rain-detective.png',
    subtitles: 'EN / TH',
    story:
      'In a rain-slicked neon district, Detective Aria tracks a rogue data courier across glowing rooftops before uncovering a conspiracy inside the central tower.',
    negativePrompt: 'blurry faces, flickering lights, distorted hands',
    acts: [
      {
        label: 'Act I — Setup',
        text: 'In a rain-drenched neon district, Detective Aria intercepts an encrypted memory shard from a fleeing courier.',
      },
      {
        label: 'Act II — Key Events & Conflict',
        text: "Aria tracks the signal to the abandoned sky-rail terminal, evading autonomous security drones with Kai's aerial navigation.",
      },
      {
        label: 'Plot Twist',
        text: "The shard's biometric lock matches Aria's own vanished partner, revealing the central tower's directorate erased their mission logs.",
      },
      {
        label: 'Act III — Ending',
        text: "Aria broadcasts the decrypted archive across the city skyline at dawn, clearing her partner's name as rain gives way to golden light.",
      },
    ],
    cast: [
      {
        name: 'Detective Aria',
        role: 'LEAD',
        roleSubtitle: 'Lead Investigator',
        description: 'Sharp-eyed, stoic investigator. Dark navy trench coat, amber rim-lit silhouette.',
      },
      {
        name: 'Kai',
        role: 'ALLY',
        roleSubtitle: 'Sky Courier',
        description: 'Resourceful sky-courier. Aviator goggles, weathered leather flight jacket.',
      },
    ],
    scenes: [
      { id: 1, label: 'Scene 1', caption: 'Rainy neon alley — Aria inspects the fallen courier shard.', time: '00:00' },
      { id: 2, label: 'Scene 2', caption: 'Rooftop pursuit across holographic billboards.', time: '01:45' },
      { id: 3, label: 'Scene 3', caption: 'Kai joins from the sky-rail catwalk.', time: '03:42' },
      { id: 4, label: 'Scene 4', caption: 'Drone ambush inside the abandoned terminal.', time: '05:30' },
      { id: 5, label: 'Scene 5', caption: 'Biometric shard reveals the central tower twist.', time: '07:15' },
      { id: 6, label: 'Scene 6', caption: 'Dawn skyline broadcast and city awakening.', time: '08:50' },
    ],
  },
  {
    id: 'sakura-bridge-chronicles',
    title: 'Sakura Bridge Chronicles',
    style: 'Niji Style',
    mode: 'Image to Video',
    duration: '30:00',
    status: 'Preview Only',
    unlockCost: 120,
    date: 'Nov 27, 2026',
    thumbnail: '/images/sakura-bridge.png',
    subtitles: 'EN / TH',
    story:
      'At twilight beneath swirling cherry blossoms, a wandering ronin crosses the lantern bridge to confront a forgotten vow before the shrine gate closes.',
    negativePrompt: 'warped architecture, extra limbs, low contrast blur',
    acts: [
      {
        label: 'Act I — Setup',
        text: 'Dusk settles over the river valley as Kenji stands on the cedar bridge, listening to distant temple bells.',
      },
      {
        label: 'Act II — Key Events & Conflict',
        text: 'Swirling petals reveal spectral echoes of his former clan guarding the mountain torii.',
      },
      {
        label: 'Plot Twist',
        text: 'The sealed scroll he carries is not a battle order, but an invitation to lay down the blade.',
      },
      {
        label: 'Act III — Ending',
        text: 'Kenji places his sword beside the lantern post and walks into the warm glow of the village.',
      },
    ],
    cast: [
      {
        name: 'Kenji',
        role: 'LEAD',
        roleSubtitle: 'Wandering Ronin',
        description: 'Weathered indigo haori, calm gaze under falling cherry blossoms.',
      },
    ],
    scenes: [
      { id: 1, label: 'Scene 1', caption: 'Wide twilight establishing shot of Sakura Bridge.', time: '00:00' },
      { id: 2, label: 'Scene 2', caption: 'Gentle breeze carries petals across the river.', time: '05:10' },
      { id: 3, label: 'Scene 3', caption: 'Pagoda silhouettes against amber clouds.', time: '11:20' },
      { id: 4, label: 'Scene 4', caption: 'Approaching the great mountain torii.', time: '18:00' },
      { id: 5, label: 'Scene 5', caption: 'Unsealing the ancient vow.', time: '24:15' },
      { id: 6, label: 'Scene 6', caption: 'Lanterns ignite along the peaceful shore.', time: '27:40' },
    ],
  },
  {
    id: 'emerald-sky-couriers',
    title: 'Emerald Sky Couriers',
    style: '3D Cartoon',
    mode: 'Text to Video',
    duration: '10:00',
    status: 'Needs Approval',
    date: 'Draft Ready',
    thumbnail: '/images/emerald-sky.png',
    subtitles: 'EN / TH',
    story:
      'High above sunlit cloud canyons, young courier Leo and his luminous emerald dragon race against a rising gale to deliver the Dawn Compass.',
    negativePrompt: 'flat lighting, stiff wings, distorted proportions',
    acts: [
      {
        label: 'Act I — Setup',
        text: 'Leo and his emerald dragon soar from the floating waterfall village at sunrise.',
      },
      {
        label: 'Act II — Key Events & Conflict',
        text: 'Crosswinds fracture the sky-bridge route, forcing them to dive through the golden cloud canyon.',
      },
      {
        label: 'Plot Twist',
        text: 'The Dawn Compass resonates with the dragon’s scales, unlocking an ancient sky current.',
      },
      {
        label: 'Act III — Ending',
        text: 'They glide into the citadel bells just as the morning sun crowns the archipelago.',
      },
    ],
    cast: [
      {
        name: 'Leo',
        role: 'LEAD',
        roleSubtitle: 'Sky Courier',
        description: 'Enthusiastic young aviator with brass goggles and canvas satchel.',
      },
      {
        name: 'Verdant',
        role: 'ALLY',
        roleSubtitle: 'Emerald Dragon',
        description: 'Bioluminescent emerald scales and translucent sunlit wings.',
      },
    ],
    scenes: [
      { id: 1, label: 'Scene 1', caption: 'Takeoff over the floating waterfall islands.', time: '00:00' },
      { id: 2, label: 'Scene 2', caption: 'Banking through golden cumulus towers.', time: '01:50' },
      { id: 3, label: 'Scene 3', caption: 'The sudden canyon updraft.', time: '03:30' },
      { id: 4, label: 'Scene 4', caption: 'Resonating emerald scales light the path.', time: '05:45' },
      { id: 5, label: 'Scene 5', caption: 'High-speed glide over the winding sky river.', time: '07:20' },
      { id: 6, label: 'Scene 6', caption: 'Heroic landing at the High Citadel.', time: '09:00' },
    ],
  },
  {
    id: 'skyline-whiskers',
    title: 'Skyline Whiskers',
    style: '2D Cartoon',
    mode: 'Flash Generate',
    duration: '10:00',
    status: 'Rendering',
    progress: 66,
    eta: '~2m 15s left',
    date: 'Rendering',
    thumbnail: '/images/skyline-whiskers.png',
    subtitles: 'EN / TH',
    story:
      'From the rooftop of Nekomata’s Rest, a streetwise ginger tabby watches hover-trains weave between neon skyscrapers on a midnight mission.',
    negativePrompt: 'blurry lineart, inconsistent fur markings',
    acts: [
      {
        label: 'Act I — Setup',
        text: 'Mikan perches beside the glowing Nekomata’s Rest sign overlooking the cyber-alley.',
      },
      {
        label: 'Act II — Key Events & Conflict',
        text: 'A speeding delivery drone drops a glowing collar tag onto the lower tramway.',
      },
      {
        label: 'Plot Twist',
        text: 'The tag projects a map to the city’s forgotten rooftop garden.',
      },
      {
        label: 'Act III — Ending',
        text: 'Mikan leads the neighborhood strays to a starlit oasis above the neon skyline.',
      },
    ],
    cast: [
      {
        name: 'Mikan',
        role: 'LEAD',
        roleSubtitle: 'Rooftop Tabby',
        description: 'Orange striped cat wearing a teal patterned bandana.',
      },
    ],
    scenes: [
      { id: 1, label: 'Scene 1', caption: "Perched on Nekomata's Rest rooftop.", time: '00:00' },
      { id: 2, label: 'Scene 2', caption: 'Hover-car streaks past the Cyber-Meow billboard.', time: '02:00' },
      { id: 3, label: 'Scene 3', caption: 'Leaping across neon fire escapes.', time: '04:00' },
      { id: 4, label: 'Scene 4', caption: 'Decoding the holographic collar beacon.', time: '06:00' },
      { id: 5, label: 'Scene 5', caption: 'Crossing the monorail beam at midnight.', time: '08:00' },
      { id: 6, label: 'Scene 6', caption: 'Arrival at the starlit sky garden.', time: '09:15' },
    ],
  },
  {
    id: 'obsidian-monolith',
    title: 'Obsidian Monolith',
    style: 'Cinematic',
    mode: 'Image to Video',
    duration: '60:00',
    status: 'Unlocked',
    date: 'Nov 24, 2026',
    thumbnail: '/images/obsidian-monolith.png',
    subtitles: 'EN / TH',
    story:
      'On an uncharted mist-shrouded exoplanet, Commander Vance approaches a fractured obsidian spire pulsing with violet cosmic energy.',
    negativePrompt: 'pixelated fog, lens artifacts, jittery camera',
    acts: [
      {
        label: 'Act I — Setup',
        text: 'After losing orbital contact, Vance trudges across ash plains beneath twin crescent moons.',
      },
      {
        label: 'Act II — Key Events & Conflict',
        text: 'The monolith splits open with violet resonance, bending gravity and helmet telemetry.',
      },
      {
        label: 'Plot Twist',
        text: 'Inside the spire’s light lies a message left by humanity’s own future expedition.',
      },
      {
        label: 'Act III — Ending',
        text: 'Vance transmits the coordinates home before stepping into the harmonic mist.',
      },
    ],
    cast: [
      {
        name: 'Commander Vance',
        role: 'LEAD',
        roleSubtitle: 'Deep-Space Explorer',
        description: 'Weathered white EVA suit, reflective gold-tinted visor.',
      },
    ],
    scenes: [
      { id: 1, label: 'Scene 1', caption: 'Misty valley approach beneath twin moons.', time: '00:00' },
      { id: 2, label: 'Scene 2', caption: 'First violet pulse from the obsidian fractures.', time: '10:00' },
      { id: 3, label: 'Scene 3', caption: 'Telemetry anomalies ripple across the dust.', time: '22:00' },
      { id: 4, label: 'Scene 4', caption: 'Touching the resonant stone surface.', time: '35:00' },
      { id: 5, label: 'Scene 5', caption: 'Star-map projection in the mist.', time: '48:00' },
      { id: 6, label: 'Scene 6', caption: 'Transmission sent into orbit.', time: '56:00' },
    ],
  },
  {
    id: 'clockwork-lantern',
    title: 'Clockwork Lantern',
    style: '3D Cartoon',
    mode: 'Flash Generate',
    duration: '10:00',
    status: 'Unlocked',
    date: 'Nov 20, 2026',
    thumbnail: '/images/clockwork-lantern.png',
    subtitles: 'EN / TH',
    story:
      'A tiny brass clockwork robot discovers a forgotten star-map inside an attic workshop and builds a paper-wing glider to reach the floating lighthouse.',
    negativePrompt: 'melted gears, harsh shadows, crooked eyes',
    acts: [
      {
        label: 'Act I — Setup',
        text: 'Under warm fairy lights in a dusty attic, Pip winds his chest key and lifts a glowing brass lantern.',
      },
      {
        label: 'Act II — Key Events & Conflict',
        text: 'A sudden gust scatters his parchment blueprints out into the starry night sky.',
      },
      {
        label: 'Plot Twist',
        text: 'The lantern’s flame reacts to starlight, lifting his paper-wing glider upward.',
      },
      {
        label: 'Act III — Ending',
        text: 'Pip docks at the floating lighthouse and rekindles its beacon across the Milky Way.',
      },
    ],
    cast: [
      {
        name: 'Pip',
        role: 'LEAD',
        roleSubtitle: 'Clockwork Automaton',
        description: 'Miniature brass robot with warm glowing eyes and exposed chest gears.',
      },
    ],
    scenes: [
      { id: 1, label: 'Scene 1', caption: 'Awakening on the oak workbench.', time: '00:00' },
      { id: 2, label: 'Scene 2', caption: 'Holding the warm lantern by the starry attic window.', time: '01:40' },
      { id: 3, label: 'Scene 3', caption: 'Assembling the paper-wing glider.', time: '03:20' },
      { id: 4, label: 'Scene 4', caption: 'Leap into the Milky Way breeze.', time: '05:10' },
      { id: 5, label: 'Scene 5', caption: 'Navigating past sleeping rooftops.', time: '07:05' },
      { id: 6, label: 'Scene 6', caption: 'Rekindling the floating lighthouse.', time: '08:55' },
    ],
  },
]

export const INITIAL_TRANSACTIONS = [
  {
    date: '2026-11-28',
    id: 'TXN-98421',
    description: 'Permanent Film Unlock — Neon Rain Detective',
    method: 'Token Wallet',
    amount: '-120 Tokens',
    amountTone: 'negative',
    type: 'usage',
    status: 'Completed',
  },
  {
    date: '2026-11-25',
    id: 'TXN-98380',
    description: 'Plus Subscription Monthly Renewal',
    method: 'Visa •••• 4242',
    amount: '฿ 399.00',
    amountTone: 'neutral',
    type: 'payment',
    status: 'Paid',
  },
  {
    date: '2026-11-25',
    id: 'TXN-98379',
    description: 'Plus Monthly Token Allocation',
    method: 'Subscription Benefit',
    amount: '+1,400 Tokens',
    amountTone: 'positive',
    type: 'payment',
    status: 'Credited',
  },
  {
    date: '2026-11-18',
    id: 'TXN-98104',
    description: 'Token Package Top-Up (250 Tokens)',
    method: 'PromptPay QR',
    amount: '฿ 99.00',
    amountTone: 'neutral',
    type: 'payment',
    status: 'Paid',
  },
]

export const INITIAL_CARDS = [
  {
    id: 'card-4242',
    brand: 'VISA',
    last4: '4242',
    expiry: '08/2028',
    holder: 'Narin K.',
    isDefault: true,
  },
  {
    id: 'card-8819',
    brand: 'MC',
    last4: '8819',
    expiry: '11/2027',
    holder: 'Narin K.',
    isDefault: false,
  },
]

export const SUBSCRIPTION_PLANS = [
  {
    id: 'Free',
    title: 'Free Subscription',
    subtitle: 'Turn your ideas into stories and discover AI filmmaking.',
    price: '0 ฿',
    period: '/ Month',
    benefits: [
      'Essential AI story generation',
      'Basic character design',
      'Video preview playback (FR-35)',
    ],
    checkTone: 'green',
  },
  {
    id: 'Plus',
    title: 'Plus Subscription',
    subtitle: 'Unlock more creative possibilities with enhanced AI capabilities.',
    price: '399 ฿',
    period: '/ Month',
    benefits: [
      '1,400 monthly Token allocation',
      'Advanced Image-to-Video motion',
      'Priority rendering queue',
      '1080p HD permanent video unlock',
    ],
    checkTone: 'orange',
  },
  {
    id: 'Pro',
    title: 'Pro Subscription',
    subtitle: 'Take full creative control with studio-grade production power.',
    price: '699 ฿',
    period: '/ Month',
    benefits: [
      '3,500 monthly Token allocation',
      'Full 60-minute short film support',
      'Multi-character continuity lock',
      'Fastest GPU rendering tier',
    ],
    checkTone: 'green',
  },
]

export const TOKEN_PACKAGES = [
  { id: 'tok-100', tokens: 100, label: '100 Token', price: '฿ 49', badge: null },
  { id: 'tok-250', tokens: 250, label: '250 Token', price: '฿ 99', badge: { text: 'Best Saving', tone: 'amber' } },
  { id: 'tok-600', tokens: 600, label: '600 Token', price: '฿ 199', badge: null },
  {
    id: 'tok-1400',
    tokens: 1400,
    label: '1,400 Token',
    price: '฿ 399',
    badge: { text: 'Recommend', tone: 'orange' },
    featured: true,
  },
  { id: 'tok-3200', tokens: 3200, label: '3,200 Token', price: '฿ 799', badge: null },
  { id: 'tok-7000', tokens: 7000, label: '7,000 Token', price: '฿ 1,499', badge: { text: 'Best Value', tone: 'green' } },
]
