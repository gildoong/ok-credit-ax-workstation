import React from 'react';

export type MascotMood = 'idle' | 'thinking' | 'shield' | 'alert';

interface EutternMascotProps {
  mood?: MascotMood;
  size?: 'sm' | 'md' | 'lg' | 'xl';
  showBadge?: boolean;
  className?: string;
}

const SIZE_PX: Record<NonNullable<EutternMascotProps['size']>, number> = {
  sm: 32,
  md: 42,
  lg: 76,
  xl: 112,
};

/**
 * '읏턴이 (Eut-tern)' — OK '읏' 조형 모티브에서 영감을 받아 직접 디자인한 오리지널 주니어 AI 인턴 캐릭터 SVG.
 * - 주황색 수습 히어로 헬멧 + 데이터 분석가 안경 + 목걸이형 [AI INTERN] 사원증 + 미니 망토
 * - 원본 상표/마스코트 이미지를 복제하지 않은 100% 자체 제작 기하학 벡터 일러스트
 */
export const EutternMascot: React.FC<EutternMascotProps> = ({
  mood = 'idle',
  size = 'md',
  showBadge = false,
  className = '',
}) => {
  const px = SIZE_PX[size];
  const isCompact = size === 'sm' || size === 'md';

  return (
    <div className={`inline-flex flex-col items-center select-none ${className}`}>
      <svg
        width={px}
        height={px}
        viewBox="0 0 120 120"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-label="읏턴이 AI 인턴 캐릭터"
      >
        {/* Subtle warm background halo on large sizes */}
        {!isCompact && (
          <circle cx="60" cy="62" r="52" fill="#FFF3EB" stroke="#FFD7BF" strokeWidth="1.5" />
        )}

        {/* Junior Hero Mini Cape (back) */}
        <path
          d="M28 82L18 106C17.2 108 18.7 110 20.8 110H99.2C101.3 110 102.8 108 102 106L92 82H28Z"
          fill="#E04800"
        />

        {/* Body / Crisp Intern Shirt & Suit Jacket */}
        <path
          d="M31 84C31 76.8 36.8 71 44 71H76C83.2 71 89 76.8 89 84V108C89 110.2 87.2 112 85 112H35C32.8 112 31 110.2 31 108V84Z"
          fill="#262320"
        />
        {/* White Shirt V-neck */}
        <path d="M49 72L60 88L71 72H49Z" fill="#FFFFFF" />

        {/* Orange Intern Lanyard Strap */}
        <path
          d="M47 72L56 92H64L73 72"
          stroke="#FF5800"
          strokeWidth="3.5"
          strokeLinecap="round"
          strokeLinejoin="round"
        />

        {/* Intern ID Pass Card ([AI 인턴] 사원증) */}
        <rect
          x="48"
          y="89"
          width="24"
          height="18"
          rx="3"
          fill="#FFFFFF"
          stroke="#D6D1C7"
          strokeWidth="1.5"
        />
        <rect x="48" y="89" width="24" height="5" rx="1.5" fill="#FF5800" />
        <line x1="52" y1="98" x2="68" y2="98" stroke="#262320" strokeWidth="2" strokeLinecap="round" />
        <line x1="54" y1="102.5" x2="66" y2="102.5" stroke="#9C958B" strokeWidth="1.5" strokeLinecap="round" />

        {/* Junior Antenna ('!' exclamation energy bulb) */}
        <line x1="60" y1="10" x2="60" y2="21" stroke="#262320" strokeWidth="3.5" strokeLinecap="round" />
        <circle
          cx="60"
          cy="9"
          r="5.5"
          fill={mood === 'shield' ? '#D92D20' : '#FF5800'}
          stroke="#262320"
          strokeWidth="2.5"
        />
        {mood === 'thinking' && (
          <>
            <path d="M44 8C41 11 41 15 44 18" stroke="#FF5800" strokeWidth="2.2" strokeLinecap="round" />
            <path d="M76 8C79 11 79 15 76 18" stroke="#FF5800" strokeWidth="2.2" strokeLinecap="round" />
          </>
        )}

        {/* Junior Helmet Shell (OK Vivid Orange) */}
        <rect
          x="22"
          y="20"
          width="76"
          height="58"
          rx="26"
          fill="#FF5800"
          stroke="#262320"
          strokeWidth="3"
        />
        {/* Helmet Top Specular Highlight */}
        <path
          d="M38 27C45 24.5 55 24 66 25.5"
          stroke="#FF8B4D"
          strokeWidth="3"
          strokeLinecap="round"
        />

        {/* Helmet Forehead 'ㅇ' Emblem (Top part of '읏' motif!) */}
        <circle cx="60" cy="31" r="4.5" fill="#FFFFFF" stroke="#262320" strokeWidth="2" />

        {/* Ear Pods */}
        <rect x="16" y="42" width="8" height="18" rx="4" fill="#262320" />
        <rect x="96" y="42" width="8" height="18" rx="4" fill="#262320" />

        {/* Warm Cream Face Visor */}
        <rect
          x="29"
          y="38"
          width="62"
          height="34"
          rx="15"
          fill="#FFFBF7"
          stroke="#262320"
          strokeWidth="2.5"
        />

        {/* Data Analyst Glasses + Eyes (Middle 'ㅡ' bridge motif of '읏') */}
        <circle cx="46" cy="52" r="8.5" fill="#FFFFFF" stroke="#262320" strokeWidth="2.4" />
        <circle cx="74" cy="52" r="8.5" fill="#FFFFFF" stroke="#262320" strokeWidth="2.4" />
        {/* Horizontal 'ㅡ' bar connecting the glasses */}
        <line x1="54.5" y1="52" x2="65.5" y2="52" stroke="#262320" strokeWidth="2.8" strokeLinecap="round" />

        {/* Eyes inside glasses by mood */}
        {mood === 'thinking' ? (
          <>
            <path d="M42.5 52H49.5" stroke="#FF5800" strokeWidth="2.8" strokeLinecap="round" />
            <path d="M70.5 52H77.5" stroke="#FF5800" strokeWidth="2.8" strokeLinecap="round" />
          </>
        ) : mood === 'shield' ? (
          <>
            <circle cx="46" cy="52" r="3" fill="#262320" />
            <circle cx="74" cy="52" r="3" fill="#262320" />
            <path d="M40 44L51 46.5" stroke="#262320" strokeWidth="2.2" strokeLinecap="round" />
            <path d="M80 44L69 46.5" stroke="#262320" strokeWidth="2.2" strokeLinecap="round" />
          </>
        ) : (
          <>
            <circle cx="46.5" cy="52" r="3.1" fill="#262320" />
            <circle cx="74.5" cy="52" r="3.1" fill="#262320" />
            <circle cx="47.8" cy="50.7" r="1" fill="#FFFFFF" />
            <circle cx="75.8" cy="50.7" r="1" fill="#FFFFFF" />
          </>
        )}

        {/* Subtle Cheek Warmth */}
        <ellipse cx="36" cy="59" rx="3.2" ry="1.8" fill="#FFB594" />
        <ellipse cx="84" cy="59" rx="3.2" ry="1.8" fill="#FFB594" />

        {/* Mouth ('ㅅ' smile/chevron bottom motif of '읏') */}
        {mood === 'shield' ? (
          <line x1="55" y1="64" x2="65" y2="64" stroke="#262320" strokeWidth="2.5" strokeLinecap="round" />
        ) : mood === 'alert' ? (
          <circle cx="60" cy="64" r="3" fill="#FF5800" />
        ) : (
          <path
            d="M55 62.5C56.8 65.2 63.2 65.2 65 62.5"
            stroke="#262320"
            strokeWidth="2.5"
            strokeLinecap="round"
          />
        )}

        {/* Mood Accessory Badge (Bottom-Right Corner) */}
        {mood === 'shield' && (
          <g transform="translate(78, 76)">
            <path
              d="M16 2L30 7V17C30 25.5 24 31.8 16 35C8 31.8 2 25.5 2 17V7L16 2Z"
              fill="#FF5800"
              stroke="#FFFFFF"
              strokeWidth="2.5"
            />
            <path
              d="M11.5 18L14.8 21.3L21 14.5"
              stroke="#FFFFFF"
              strokeWidth="2.8"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </g>
        )}

        {mood === 'alert' && (
          <g transform="translate(80, 76)">
            <circle cx="16" cy="16" r="14" fill="#D92D20" stroke="#FFFFFF" strokeWidth="2.5" />
            <line x1="16" y1="9.5" x2="16" y2="17.5" stroke="#FFFFFF" strokeWidth="3" strokeLinecap="round" />
            <circle cx="16" cy="22.5" r="1.8" fill="#FFFFFF" />
          </g>
        )}
      </svg>

      {showBadge && (
        <span className="mt-1.5 inline-flex items-center gap-1 rounded-full bg-[#262320] px-2.5 py-0.5 text-[11px] font-semibold tracking-tight text-white">
          <span className="h-1.5 w-1.5 rounded-full bg-[#FF5800]" />
          읏턴 · 여신진단 AI 인턴
        </span>
      )}
    </div>
  );
};
