const demo =
{
  "version": "0.3",
  "fps": 30,
  "width": 1280,
  "height": 720,
  "frames": 180,
  "threshold": 0.62,
  "shutter": 180,
  "samples": 3,
  "tracks": {
    "zoom": [
      {
        "f": 0,
        "v": 1.01,
        "mode": "bezier",
        "cp": [
          0.4,
          1.01,
          0.75,
          1.026
        ]
      },
      {
        "f": 20,
        "v": 1.036,
        "mode": "bezier",
        "linked": true,
        "cp": [
          0.2,
          1.046,
          0.75,
          1.095
        ]
      },
      {
        "f": 45,
        "v": 1.095,
        "mode": "decelerate"
      },
      {
        "f": 60,
        "v": 1.018,
        "mode": "expo"
      },
      {
        "f": 80,
        "v": 1.065,
        "mode": "sine"
      },
      {
        "f": 120,
        "v": 1.008,
        "mode": "sine"
      },
      {
        "f": 162,
        "v": 1.075,
        "mode": "decelerate"
      },
      {
        "f": 179,
        "v": 1.01,
        "mode": "auto"
      }
    ],
    "x": [
      {
        "f": 0,
        "v": 0,
        "mode": "auto"
      },
      {
        "f": 35,
        "v": 0.005,
        "mode": "auto"
      },
      {
        "f": 65,
        "v": 0,
        "mode": "auto"
      },
      {
        "f": 80,
        "v": -0.009,
        "mode": "auto"
      },
      {
        "f": 110,
        "v": 0,
        "mode": "auto"
      },
      {
        "f": 179,
        "v": 0,
        "mode": "auto"
      }
    ],
    "y": [
      {
        "f": 0,
        "v": 0,
        "mode": "auto"
      },
      {
        "f": 179,
        "v": 0,
        "mode": "auto"
      }
    ],
    "roll": [
      {
        "f": 0,
        "v": 0,
        "mode": "auto"
      },
      {
        "f": 34,
        "v": -0.65,
        "mode": "auto"
      },
      {
        "f": 48,
        "v": 0.48,
        "mode": "auto"
      },
      {
        "f": 60,
        "v": 0,
        "mode": "auto"
      },
      {
        "f": 81,
        "v": -0.35,
        "mode": "auto"
      },
      {
        "f": 103,
        "v": 0,
        "mode": "auto"
      },
      {
        "f": 179,
        "v": 0,
        "mode": "auto"
      }
    ],
    "shake": [
      {
        "f": 0,
        "v": 0,
        "mode": "auto"
      },
      {
        "f": 40,
        "v": 0,
        "mode": "accelerate"
      },
      {
        "f": 45,
        "v": 0.004,
        "mode": "snap"
      },
      {
        "f": 56,
        "v": 0,
        "mode": "auto"
      },
      {
        "f": 179,
        "v": 0,
        "mode": "auto"
      }
    ],
    "glow": [
      {
        "f": 0,
        "v": 0,
        "mode": "auto"
      },
      {
        "f": 40,
        "v": 0,
        "mode": "accelerate"
      },
      {
        "f": 45,
        "v": 0.23,
        "mode": "snap"
      },
      {
        "f": 56,
        "v": 0,
        "mode": "auto"
      },
      {
        "f": 75,
        "v": 0,
        "mode": "sine"
      },
      {
        "f": 80,
        "v": 0.14,
        "mode": "decelerate"
      },
      {
        "f": 94,
        "v": 0,
        "mode": "auto"
      },
      {
        "f": 179,
        "v": 0,
        "mode": "auto"
      }
    ],
    "speed": [
      {
        "f": 0,
        "v": 1,
        "mode": "sine"
      },
      {
        "f": 15,
        "v": 0.5,
        "mode": "sine"
      },
      {
        "f": 45,
        "v": 1.5,
        "mode": "sine"
      },
      {
        "f": 60,
        "v": 1,
        "mode": "sine"
      },
      {
        "f": 75,
        "v": 1.6,
        "mode": "sine"
      },
      {
        "f": 105,
        "v": 0.4,
        "mode": "sine"
      },
      {
        "f": 120,
        "v": 1,
        "mode": "sine"
      },
      {
        "f": 135,
        "v": 0.65,
        "mode": "sine"
      },
      {
        "f": 163,
        "v": 1.35,
        "mode": "sine"
      },
      {
        "f": 178,
        "v": 1,
        "mode": "linear"
      },
      {
        "f": 179,
        "v": 1,
        "mode": "auto"
      }
    ]
  }
}
