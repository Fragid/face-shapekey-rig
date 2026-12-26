"""스프라이트 입 — 모음 슬라이더 + 크기 보간.

입 모양 칸을 닫힘 · A · I · U · E · O (+ 직접 추가한 입)로 지정하고, 리그의
슬라이더(0~1)로 움직인다. 그림끼리는 섞을 수 없으므로:

  1. 칸마다 그림이 차지하는 영역(중심·폭·높이)을 재 둔다.
  2. 슬라이더 값으로 그 영역을 섞는다 (A 0.5 + O 0.5 = 둘의 중간 크기).
  3. 값이 가장 큰 입의 그림을 그 중간 크기로 늘이거나 줄여서 보여 준다.

계산은 전부 셰이더 노드 그룹 안에서 한다 (드라이버는 "슬라이더 값 읽기"뿐
→ Python 자동 실행이 꺼져 있어도, 애드온이 없어도 그대로 재생).

입 세트: 그림 한 벌(닫힘·A·I·U·E·O). 표정 프리셋이 어느 세트를 쓸지 고른다.
"""
import json

import math
import bpy

from . import atlas as AT
from .core import PV, VT, VID
from .core import _EN, _JA, _ZH, _redraw_ui, _tr, kfi
from .quiet import note as _quiet

VOWELS = ("A", "I", "U", "E", "O")
GROUP_PREFIX = "FSKR_MouthMorph_"

_T = [
    ("입 세트 만들기", "Create mouth set", "口セットを作成", "创建嘴型组"),
    ("닫힘·A·I·U·E·O 입 모양을 지정하는 세트를 만듭니다",
     "Creates the set where the Closed / A / I / U / E / O mouth shapes are "
     "assigned", "閉じ・A・I・U・E・O の口形を割り当てるセットを作ります",
     "创建用于指定 闭合·A·I·U·E·O 嘴型的组"),
    ("입 슬라이더", "Mouth sliders", "口スライダー", "嘴型滑块"),
    ("닫힘", "Closed", "閉じ", "闭合"),
    ("입 세트", "Mouth set", "口セット", "嘴型组"),
    ("입 세트 추가", "Add mouth set", "口セットを追加", "添加嘴型组"),
    ("입 그림 한 벌(닫힘·A·I·U·E·O)을 더 만듭니다. 표정 프리셋이 어느 세트를 "
     "쓸지 기억합니다",
     "Adds another set of mouth drawings (Closed / A / I / U / E / O). "
     "Expression presets remember which set to use",
     "口の絵をもう一揃い（閉じ・A・I・U・E・O）作ります。表情プリセットが"
     "どのセットを使うか記憶します",
     "再添加一套嘴型图（闭合·A·I·U·E·O）。表情预设会记住使用哪一组"),
    ("입 세트 지우기", "Remove mouth set", "口セットを削除", "删除嘴型组"),
    ("이 입 세트를 지웁니다", "Removes this mouth set",
     "この口セットを削除します", "删除此嘴型组"),
    ("이 세트 쓰기", "Use this set", "このセットを使う", "使用此组"),
    ("지금 이 입 세트를 씁니다 (키를 넣으면 프레임마다 바꿀 수 있고, 표정 "
     "프리셋에 저장됩니다)",
     "Uses this mouth set now (keyable per frame, stored in expression "
     "presets)",
     "今このセットを使います（キーでフレームごとに切替可、表情プリセットに"
     "保存されます）",
     "现在使用此嘴型组（可逐帧打关键帧，并保存到表情预设）"),
    ("추가 입 (슬라이더)", "Extra mouth (slider)", "追加の口（スライダー）",
     "额外嘴型（滑块）"),
    ("A·I·U·E·O 말고 다른 입 모양(3 입, 고양이 입 등)을 추가합니다. "
     "슬라이더가 하나 더 생깁니다",
     "Adds a mouth shape besides A/I/U/E/O (a '3' mouth, cat mouth…). "
     "One more slider appears",
     "A・I・U・E・O 以外の口形（3 の口、猫口など）を追加します。スライダーが"
     "一つ増えます",
     "添加 A·I·U·E·O 以外的嘴型（3 字嘴、猫嘴等）。会多出一个滑块"),
    ("추가 입 지우기", "Remove extra mouth", "追加の口を削除", "删除额外嘴型"),
    ("추가 입", "Extra mouth", "追加の口", "额外嘴型"),
    ("입 키 넣기", "Key mouth", "口にキーを挿入", "插入嘴型关键帧"),
    ("지금 프레임에 입 슬라이더와 입 세트 키를 넣습니다",
     "Keys the mouth sliders and mouth set on the current frame",
     "現在のフレームに口スライダーと口セットのキーを挿入します",
     "在当前帧为嘴型滑块和嘴型组插入关键帧"),
    ("입 다물기", "Close mouth", "口を閉じる", "闭嘴"),
    ("입 슬라이더를 모두 0으로 내립니다",
     "Sets every mouth slider to 0", "口スライダーをすべて 0 にします",
     "将所有嘴型滑块归零"),
    ("크기 다시 재기", "Measure sizes again", "サイズを測り直す", "重新测量尺寸"),
    ("칸마다 입 그림이 차지하는 크기를 다시 잽니다 (시트 이미지를 고쳤을 때)",
     "Measures again how much of each cell the mouth drawing fills (after "
     "editing the sheet image)",
     "各セルで口の絵が占める大きさを測り直します（シート画像を修正した時）",
     "重新测量每个格子里嘴型图所占的大小（修改图集图像后）"),
    ("이 입 모양 미세 조정", "Fine-tune this shape", "この口形を微調整",
     "微调此嘴型"),
    ("아직 칸을 안 골랐습니다 (닫힌 입으로 대신함)",
     "No cell picked yet (closed mouth is used instead)",
     "まだセルを選んでいません（閉じ口で代用）",
     "尚未选择格子（以闭合嘴型代替）"),
    ("기본 세트의 같은 모양을 씀", "Uses the same shape from the default set",
     "基本セットの同じ形を使用", "使用默认组的相同嘴型"),
    ("값이 가장 큰 입의 그림을, 슬라이더대로 섞은 크기로 늘이거나 줄여서 "
     "보여 줍니다",
     "Shows the drawing of the strongest slider, stretched to the size "
     "blended from all sliders",
     "値が最大の口の絵を、スライダーで混ぜた大きさに伸縮して表示します",
     "显示数值最大的嘴型图，并按滑块混合出的尺寸进行伸缩"),
    ("립싱크: 모음 슬라이더로 굽기", "Lip sync: bake to vowel sliders",
     "リップシンク: 母音スライダーにベイク", "口型同步：烘焙到元音滑块"),
    ("이 음량이면 다 벌림", "Fully open at this loudness",
     "この音量で全開", "达到此音量时完全张开"),
    ("입 세트 %d", "Mouth set %d", "口セット %d", "嘴型组 %d"),
    ("입꼬리 (− 내림 · + 올림)", "Mouth corners (− down · + up)",
     "口角（− 下げ · + 上げ）", "嘴角（− 下 · + 上）"),
    ("입꼬리 되돌리기", "Reset mouth corners", "口角をリセット", "重置嘴角"),
    ("입꼬리를 0(원래 그림)으로 되돌립니다", "Resets the mouth corners to 0",
     "口角を0（元の絵）に戻します", "将嘴角恢复为 0（原图）"),
    ("말할 때 세로로 뻐끔 (A·I·U·E·O 값만큼)",
     "Flap vertically when talking (by the A/I/U/E/O amount)",
     "話すとき縦にパクパク（A·I·U·E·Oの値の分）", "说话时纵向开合（按 A·I·U·E·O 的值）"),
    ("다물었을 때 높이", "Closed height", "閉じたときの高さ", "闭合时的高度"),
    ("추가 입을 하나 고르면 그 입의 크기를 맞출 수 있습니다",
     "Pick an extra mouth to adjust its size", "追加の口を選ぶとサイズを調整できます",
     "选择一个附加嘴型即可调整其大小"),
    ("지금 고른 추가 입 하나에만 먹고, 입마다 따로 저장됩니다",
     "Applies only to the extra mouth picked now; saved per mouth",
     "今選んでいる追加の口だけに効き、口ごとに保存されます",
     "仅作用于当前选择的附加嘴型，并按嘴型分别保存"),
    ("추가 입 위치·크기", "Extra mouth position · size", "追加の口の位置・サイズ",
     "附加嘴型的位置·大小"),
    ("시트에서 고른 추가 입에만 먹습니다 · 닫힘·A·I·U·E·O는 각 칸의 톱니에서",
     "Applies only to the extra mouth picked from the sheet · closed/A/I/U/E/O "
     "use the gear on each slot",
     "シートから選んだ追加の口だけに効きます · 閉じ・A·I·U·E·Oは各枠の歯車で",
     "仅作用于从图集选择的附加嘴型 · 闭合·A·I·U·E·O 在各格的齿轮中调整"),
    ("입 전체 위치·크기 (모든 입 공통)", "Whole mouth position · size (all mouths)",
     "口全体の位置・サイズ（全ての口に共通）", "整个嘴的位置·大小（所有嘴型通用）"),
    ("추가 입 (시트에서 바로 고르기)", "Extra mouth (pick straight from the sheet)",
     "追加の口（シートから直接選ぶ）", "附加嘴型（直接从图集选择）"),
    ("추가 입 고르기", "Pick extra mouth", "追加の口を選ぶ", "选择附加嘴型"),
    ("시트의 이 칸을 추가 입으로 씁니다 (A·I·U·E·O보다 먼저 보임). '없음'은 "
     "슬라이더대로 돌아갑니다",
     "Uses this sheet cell as the extra mouth (shown instead of A/I/U/E/O). "
     "'None' returns to the sliders",
     "シートのこのセルを追加の口として使います（A·I·U·E·Oより優先）。"
     "「なし」でスライダーに戻ります",
     "将图集的此格用作附加嘴型（优先于 A·I·U·E·O）。“无”则回到滑块"),
    ("고르면 A·I·U·E·O 대신 이 입이 보입니다 · '없음'이면 슬라이더대로",
     "When picked, this mouth shows instead of A/I/U/E/O · 'None' = sliders",
     "選ぶとA·I·U·E·Oの代わりにこの口が表示 · 「なし」ならスライダー通り",
     "选择后显示此嘴型而非 A·I·U·E·O · “无”则按滑块"),
    ("없음", "None", "なし", "无"),
    ("추가 입", "Extra mouth", "追加の口", "附加嘴型"),
    ("시선 타깃 (얼굴 앞 컨트롤러)", "Gaze target (in front of the face)",
     "視線ターゲット（顔の前のコントローラー）", "视线目标（脸前控制器）"),
    ("얼굴 앞 타깃으로 바꾸기", "Switch to the face-front target",
     "顔の前のターゲットに変更", "改为脸前目标"),
    ("네모 = 두 눈 같이 · 동그라미 = 한쪽 눈만",
     "Rectangle = both eyes · circles = one eye each",
     "四角 = 両目 · 丸 = 片目ずつ", "方框 = 双眼 · 圆圈 = 单眼"),
    ("아직 시선을 따라가는 파츠가 없습니다", "No part follows the gaze yet",
     "視線に追従するパーツがまだありません", "还没有跟随视线的部件"),
    ("아래에서 눈동자 파츠 이름을 체크하세요",
     "Check the pupil part names below", "下で瞳のパーツ名にチェックを入れてください",
     "请在下方勾选瞳孔部件的名称"),
    ("눈동자 파츠 한 번에 켜기 (%s)", "Turn on the pupil parts at once (%s)",
     "瞳のパーツを一括でオン (%s)", "一键开启瞳孔部件 (%s)"),
    ("눈동자 파츠 한 번에 켜기", "Turn on the pupil parts at once",
     "瞳のパーツを一括でオン", "一键开启瞳孔部件"),
    ("이름이 눈동자·홍채·하이라이트(Pupil, Iris, HL)인 파츠의 '시선 따라가기'를 "
     "한 번에 켭니다",
     "Turns on gaze following for parts named pupil / iris / highlight",
     "名前が瞳・虹彩・ハイライトのパーツの視線追従を一括でオンにします",
     "一键开启名称为瞳孔/虹膜/高光的部件的视线跟随"),
    ("배율", "Amount", "倍率", "倍率"),
    ("틀 색", "Frame color", "枠の色", "框颜色"),
    ("손잡이 색", "Handle color", "ハンドルの色", "手柄颜色"),
    ("위의 '립싱크: 모음 슬라이더로 굽기'를 켜 주세요",
     "Turn on 'Lip sync: bake to vowel sliders' above",
     "上の「リップシンク: 母音スライダーにベイク」をオンにしてください",
     "请开启上方的“口型同步：烘焙到元音滑块”"),
    ("뷰포트 입 패드", "Viewport mouth pad", "ビューポートの口パッド", "视口嘴型面板"),
    ("비움", "Empty", "空き", "空"),
    ("패드 칸에 입 지정", "Assign a mouth to the pad slot", "パッドの枠に口を割り当て",
     "为面板格指定嘴型"),
    ("뷰포트 입 패드의 이 방향에 둘 입을 고릅니다. 패드에 없는 입은 옆에 "
     "슬라이더로 나옵니다",
     "Pick the mouth for this direction of the viewport mouth pad. Mouths "
     "not on the pad get a slider beside it",
     "ビューポートの口パッドのこの方向に置く口を選びます。パッドにない口は"
     "横にスライダーで出ます",
     "选择放在视口嘴型面板此方向的嘴型。不在面板上的嘴型会在旁边显示为滑块"),
    ("패드 배치 · 아래 가운데 = 닫힘, 끝으로 갈수록 크게",
     "Pad layout · center = closed, bigger toward the edge",
     "パッド配置 · 中央 = 閉じ、端ほど大きく", "面板布局 · 中心 = 闭合，越靠边越大"),
    ("뷰포트 입 슬라이더", "Viewport mouth sliders", "ビューポートの口スライダー",
     "视口嘴型滑块"),
    ("입 위치·크기", "Mouth position · size", "口の位置・サイズ", "嘴的位置·大小"),
    ("좌우", "Left/right", "左右", "左右"),
    ("입을 원래 자리로 되돌리기", "Put the mouth back where it was",
     "口を元の位置に戻す", "将嘴恢复到原位"),
    ("입으로 바꾸면서 틀어진 위치와 크기를, 바꾸기 전 자리로 되돌립니다",
     "Restores the position and size that shifted when the part was turned "
     "into the mouth", "口に変えたときにずれた位置とサイズを元に戻します",
     "恢复转换为嘴时偏移的位置和大小"),
    ("상하", "Up/down", "上下", "上下"),
    ("뷰포트에서 잡아서 옮기기 (Ctrl+T)", "Grab and move in the viewport (Ctrl+T)",
     "ビューポートでつかんで動かす (Ctrl+T)", "在视口中抓取移动 (Ctrl+T)"),
    ("입은 '입' 탭에서 조절합니다", "The mouth is adjusted in the 'Mouth' tab",
     "口は「口」タブで調整します", "嘴在“嘴”选项卡中调整"),
    ("'입' 탭 열기", "Open the 'Mouth' tab", "「口」タブを開く", "打开“嘴”选项卡"),
    ("⑥ 입 (슬라이더·립싱크)", "⑥ Mouth (sliders · lip sync)",
     "⑥ 口（スライダー・リップシンク）", "⑥ 嘴（滑块·口型同步）"),
    ("이 파츠를 입으로 쓰기", "Use this part as the mouth",
     "このパーツを口として使う", "将此部件用作嘴"),
    ("이미 올려 둔 입 그림 파츠를 입 슬라이더로 움직이는 입으로 바꿉니다. 지금 "
     "보이는 그림이 닫힌 입이 되고, 위치와 크기는 그대로입니다",
     "Turns a mouth drawing you already placed into a slider-driven mouth. "
     "The drawing shown now becomes the closed mouth; position and size stay",
     "すでに置いた口の絵パーツを、スライダーで動く口に変えます。今見えている"
     "絵が閉じ口になり、位置とサイズはそのままです",
     "将已放置的嘴型图部件变为由滑块驱动的嘴。当前显示的图成为闭合嘴型，"
     "位置和大小不变"),
    ("이 파츠의 시트를 찾지 못했습니다", "Couldn't find this part's sheet",
     "このパーツのシートが見つかりません", "找不到此部件的图集"),
    ("입 만들기", "Create mouth", "口を作る", "创建嘴"),
    ("입 모양 시트로 입 파츠를 만듭니다. 시트를 안 골랐으면 이미지 파일을 고르는 "
     "창이 뜹니다 (오른쪽에서 열·행 수 입력)",
     "Creates the mouth part from a mouth-shape sheet. Without a sheet, a "
     "file browser opens (enter columns/rows on the right)",
     "口形シートから口パーツを作ります。シート未選択なら画像ファイル選択が"
     "開きます（右側で列・行数を入力）",
     "用嘴型图集创建嘴部件。未选择图集时会打开文件浏览器（在右侧输入列/行数）"),
    ("① 얼굴 캔버스를 먼저 만드세요", "Create the ① face canvas first",
     "先に ① 顔キャンバスを作ってください", "请先创建 ① 脸部画布"),
    ("입 파츠를 만들지 못했습니다", "Couldn't create the mouth part",
     "口パーツを作れませんでした", "未能创建嘴部件"),
    ("올려 둔 입 그림 파츠가 있습니다", "There is a mouth drawing part already",
     "すでに口の絵パーツがあります", "已有嘴型图部件"),
    ("'%s' 파츠를 입으로 쓰기", "Use the '%s' part as the mouth",
     "「%s」パーツを口として使う", "将“%s”部件用作嘴"),
    ("지금 보이는 그림이 닫힌 입이 됩니다 · 위치와 크기는 그대로",
     "The drawing shown now becomes the closed mouth · position and size stay",
     "今見えている絵が閉じ口になります · 位置とサイズはそのまま",
     "当前显示的图成为闭合嘴型 · 位置和大小不变"),
    ("시트 '%s' 로 입 만들기", "Create mouth from sheet '%s'",
     "シート「%s」で口を作る", "用图集“%s”创建嘴"),
    ("입 시트 이미지를 불러와서 만들기", "Load a mouth sheet image and create",
     "口シート画像を読み込んで作る", "加载嘴型图集图像并创建"),
    ("칸마다 입 모양이 하나씩 그려진 이미지 한 장이면 됩니다",
     "One image with one mouth shape drawn per cell is all you need",
     "セルごとに口形が一つ描かれた画像一枚で十分です",
     "只需一张每格画有一个嘴型的图像"),
    ("4. 여기에 입 시트가 생기면 닫힘·A·I·U·E·O 칸을 고르고 슬라이더로 움직임",
     "4. Once the mouth sheet appears here, pick the Closed / A / I / U / E / "
     "O cells and move them with the sliders",
     "4. ここに口シートができたら 閉じ・A・I・U・E・O のセルを選び、スライダーで"
     "動かします",
     "4. 嘴型图集出现在这里后，选择 闭合·A·I·U·E·O 格子并用滑块控制"),
    ("닫힘·A·I·U·E·O 칸을 고르고 슬라이더로 움직입니다",
     "Pick the Closed / A / I / U / E / O cells and move them with the "
     "sliders", "閉じ・A・I・U・E・O のセルを選び、スライダーで動かします",
     "选择 闭合·A·I·U·E·O 格子并用滑块控制"),
    ("입 모양 칸은 ⑥ 입 패널에서 지정합니다",
     "Mouth shape cells are assigned in the ⑥ Mouth panel",
     "口形のセルは ⑥ 口パネルで割り当てます", "嘴型格子在 ⑥ 嘴 面板中指定"),
    ("시트 이미지를 읽을 수 없어 크기를 재지 못했습니다",
     "Couldn't read the sheet image to measure sizes",
     "シート画像を読めずサイズを測れませんでした",
     "无法读取图集图像，未能测量尺寸"),
    ("예전 시퀀스 방식을 새 입 슬라이더로 옮겼습니다. 립싱크는 다시 구워 주세요",
     "Converted the old sequences to the new mouth sliders. Please bake "
     "lip sync again",
     "旧シーケンス方式を新しい口スライダーに移行しました。リップシンクは"
     "再ベイクしてください",
     "已将旧的序列方式转换为新的嘴型滑块。请重新烘焙口型同步"),
    ("뷰포트 슬라이더 컨트롤러는 다음 버전에서 추가됩니다",
     "Viewport slider controllers come in the next version",
     "ビューポートのスライダーコントローラーは次のバージョンで追加されます",
     "视口滑块控制器将在下一版本添加"),
]
for _k, _e, _j, _z in _T:
    _EN[_k], _JA[_k], _ZH[_k] = _e, _j, _z


# ------------------------------------------------------------------
# 이름
# ------------------------------------------------------------------

def keys(it):
    """이 입의 칸 키 목록: 닫힘 N, 모음 다섯, 추가 입."""
    return ["N"] + list(VOWELS) + [e.key for e in it.mextras]


def label(it, k):
    if k == "N":
        return _tr("닫힘")
    if k in VOWELS:
        return k
    e = next((e for e in it.mextras if e.key == k), None)
    return e.name if e is not None else k


def prop(it, k):
    """슬라이더 리그 프로퍼티 이름."""
    a = AT._apk(it)
    return ("%s_%s" % (a, k)) if a else ("fskr_at_%s_v%s" % (it.uid, k))


OPEN = "OPEN"       # 추가 입의 벌림 (모음 A·I·U·E·O 와는 따로 있는 값)
BEND = "BEND"       # 입꼬리 (-1 ~ +1): 뷰포트 슬라이더를 끄는 동안의 값 이름


def prop_open(it):
    """추가 입 벌림 (0 다묾 ~ 1 다 벌림) 리그 프로퍼티 이름."""
    return prop(it, OPEN)


def open_ensure(rig, it):
    """벌림 프로퍼티가 없으면 만든다 (기본 1 = 다 벌림). 이름을 돌려줌."""
    p = prop_open(it)
    if rig is None:
        return p
    if p not in PV(rig).keys():
        PV(rig)[p] = 1.0
        try:
            PV(rig).id_properties_ui(p).update(
                min=0.0, max=1.0, soft_min=0.0, soft_max=1.0, default=1.0,
                description="%s: extra mouth open" % it.name)
        except Exception:
            _quiet()
    elif not isinstance(PV(rig)[p], float):
        PV(rig)[p] = float(PV(rig)[p])
    return p


def prop_set(it):
    a = AT._apk(it)
    return (a + "_MouthSet") if a else ("fskr_at_%s_ms" % it.uid)


def prop_ex(it):
    """추가 입(시트에서 바로 고른 칸) 번호: -1 = 없음, 그 외 = 행×열수+열."""
    a = AT._apk(it)
    return (a + "_MouthEx") if a else ("fskr_at_%s_mx" % it.uid)


def prop_rest(it):
    """상태 입 (벌림이 '닫힘'일 때 추가 입 대신 보여 줄 칸) 번호: -1 = 없음."""
    a = AT._apk(it)
    return (a + "_MouthRest") if a else ("fskr_at_%s_mr" % it.uid)


def rest_now(rig, it):
    try:
        return int(round(float(PV(rig).get(prop_rest(it), -1))))
    except Exception:
        return -1


def rest_ensure(rig, it):
    p = prop_rest(it)
    h = PV(rig)
    if p not in h.keys():
        h[p] = -1
        try:
            h.id_properties_ui(p).update(
                min=-1, max=4096, default=-1,
                description="%s: rest mouth cell (-1 = none)" % it.name)
        except Exception:
            _quiet()
    return p


def vow_best(rig, it):
    """A·I·U·E·O (와 옛 추가 슬라이더) 중 가장 큰 값."""
    h = PV(rig)
    m = 0.0
    for k in keys(it)[1:]:
        try:
            m = max(m, float(h.get(prop(it, k), 0.0)))
        except Exception:
            _quiet()
    return m


def rest_showing(rig, it):
    """지금 화면에 상태 입이 나오고 있는가: 상태 입이 정해져 있고 입이 닫혀 있을 때.
    닫힘 = 추가 입을 골랐으면 벌림이 '입 열림 시작' 이하, 안 골랐으면 A·I·U·E·O 가
    전부 '입 열림 시작' 아래."""
    if rest_now(rig, it) < 0:
        return False
    thr = float(it.mthr)
    if ex_now(rig, it) >= 0:
        return open_now(rig, it) <= thr + 1e-5
    return vow_best(rig, it) <= thr - 1e-5


def ex_edit(rig, it):
    """위치 · 크기 설정을 지금 고치는 칸: 상태 입이 화면에 나오는 중이면 그 칸,
    아니면 고른 추가 입."""
    if rest_showing(rig, it):
        return rest_now(rig, it)
    return ex_now(rig, it)


def prop_bend(it):
    """입꼬리 (-1 내려감 ~ 0 ~ +1 올라감)."""
    a = AT._apk(it)
    return (a + "_MouthCurve") if a else ("fskr_at_%s_mb" % it.uid)


def ex_now(rig, it):
    try:
        return int(round(float(PV(rig).get(prop_ex(it), -1))))
    except Exception:
        return -1


_EX_OK = {}


def ex_allowed(it):
    """추가 입으로 고를 수 있는 칸 번호: 그림이 있는 칸 중 A·I·U·E·O 등
    입 세트에 이미 쓴 칸을 뺀 것. 닫힘(평상시 입) 칸은 고를 수 있다 —
    상태 입으로 쓰기 위해."""
    cols, rows = max(1, int(it.cols)), max(1, int(it.rows))
    used = sorted({(int(sl.cell[0]), int(sl.cell[1]))
                   for ms in it.msets for sl in ms.slots
                   if sl.cell[0] >= 0 and sl.key != "N"})
    sig = (it.image, cols, rows, tuple(used), "n1")
    hit = _EX_OK.get(it.uid)
    if hit is not None and hit[0] == sig:
        return hit[1]
    out = []
    for r in range(rows):
        for c in range(cols):
            if (r, c) in used:
                continue
            try:
                if measure_cell(it, r, c) is None:
                    continue                 # 빈 칸
            except Exception:
                _quiet()
            out.append(r * cols + c)
    _EX_OK[it.uid] = (sig, out)
    return out


def preload_all():
    """시트 이미지와 썸네일을 미리 다 불러 둔다 (처음 고를 때 기다리지 않게).

    * 이미지 픽셀을 읽어 메모리에 올림 + 뷰포트용 텍스처도 미리 올림
    * 칸 썸네일(입 시트 · 파츠 시트 · 파츠별)을 전부 만들어 둠
    * 입: 그림이 있는 칸·칸별 크기 측정을 미리 해 둠
    돌려주는 값: (이미지 수, 새로 만든 썸네일 묶음 수)
    """
    from . import eye as EY
    from . import face_ui as FU
    imgs, built = {}, 0
    AT._PIX_KEEP[0] = True
    try:
        for sc in bpy.data.scenes:
            s = getattr(sc, "fskr", None)
            if s is None:
                continue
            ducks = []
            for it in s.atlases:
                ducks.append((it, it.image))
            for st in getattr(s, "eyes", []):
                for sh in st.sheets:
                    try:
                        ducks.append((FU._sheet_duck(st, sh), sh.image))
                    except Exception:
                        _quiet()
                for L in st.layers:
                    if getattr(L, "image", ""):
                        try:
                            ducks.append((EY._Duck(EY._thumb_uid(st, L), L),
                                          L.image))
                        except Exception:
                            _quiet()
            for d, iname in ducks:
                img = bpy.data.images.get(iname) if iname else None
                if img is None:
                    continue
                try:
                    if img.size[0] == 0:
                        img.pixels[0]            # 아직 안 읽힌 이미지 읽기
                except Exception:
                    _quiet()
                imgs[img.name] = img
                try:
                    if not AT._thumbs_ready(d):
                        if AT._thumbs_build(d):
                            built += 1
                except Exception as e:
                    print("FSKR preload thumbs:", e)
            for it in s.atlases:
                if AT.is_morph(it) and len(it.msets):
                    try:
                        ex_allowed(it)
                    except Exception as e:
                        print("FSKR preload mouth:", e)
        if not bpy.app.background:               # 화면이 있을 때만
            for img in imgs.values():
                try:
                    img.gl_load()                # 뷰포트 텍스처 미리 올리기
                except Exception:
                    _quiet()
    finally:
        AT._PIX_KEEP[0] = False
        AT._PIX.clear()
    return len(imgs), built


def _preload_tick():
    try:
        preload_all()
        _redraw_ui(bpy.context)
    except Exception as e:
        print("FSKR preload:", e)
    return None


def _keep_tick():
    """시트 텍스처가 '오래 안 썼다'고 블렌더가 비워 버리지 않게 가끔 건드림."""
    if bpy.app.background:
        return 45.0
    try:
        seen = set()
        for sc in bpy.data.scenes:
            s = getattr(sc, "fskr", None)
            if s is None:
                continue
            names = [it.image for it in s.atlases]
            for st in getattr(s, "eyes", []):
                names += [sh.image for sh in st.sheets]
            for n in names:
                img = bpy.data.images.get(n) if n else None
                if img is not None and img.name not in seen:
                    seen.add(img.name)
                    try:
                        img.gl_touch()
                    except Exception:
                        _quiet()
    except Exception:
        _quiet()
    return 45.0


def drop_extras(s, it):
    """예전 '추가 입 슬라이더'(패드 아래쪽 칸에 들어가던 것)를 없앤다.
    추가 입은 이제 시트에서 바로 고르는 방식만 쓴다. 지웠으면 True."""
    if not len(it.mextras):
        return False
    while len(it.mextras):
        it.mextras.remove(len(it.mextras) - 1)
    sync_slots(it)
    try:
        pm = json.loads(it.get("mpad", "") or "null")
        if isinstance(pm, dict):
            it["mpad"] = json.dumps({sl: k for sl, k in pm.items()
                                     if k in VOWELS})
    except Exception:
        _quiet()
    try:
        refresh(s, it)
    except Exception as e:
        print("FSKR mouth extras:", e)
    return True


MPOS_R = 0.04       # 뷰포트 입 위치 패드: 끝까지 밀었을 때 움직이는 거리 (캔버스 대비)


def pos_props(s, it):
    """입 전체 위치의 리그 프로퍼티 (좌우, 상하). 없으면 None."""
    from . import eye as EY
    ml = EY.mouth_layers(s, it)
    if not ml or s.rig is None:
        return None
    st, L = ml[0][0], ml[0][1]
    ast, aL = EY._anim_source(s, st, L)
    P = EY._anim_props(ast, aL)
    if P[1] not in PV(s.rig).keys() or P[2] not in PV(s.rig).keys():
        return None
    return P[1], P[2], st


def pos_base(rig, it, px, py):
    """위치 패드의 가운데가 가리키는 입 위치 (처음 한 번 지금 값으로 잡음)."""
    try:
        b = list(it.get("mpos_base", []))
    except Exception:
        b = []
    if len(b) != 2:
        b = [float(PV(rig).get(px, 0.0)), float(PV(rig).get(py, 0.0))]
        it["mpos_base"] = b
    return float(b[0]), float(b[1])


def group_fresh(s, it):
    """입 노드 그룹이 지금 버전·설정과 맞는지 보고, 아니면 다시 만든다.
    (예전 버전으로 만든 파일은 추가 입 같은 새 기능의 노드가 없음)"""
    try:
        ng = bpy.data.node_groups.get(group_name(it))
        if ng is None or not len(ng.nodes) or \
                ng.get("fskr_topo", "") != _topo(s, it):
            group_build(s, it)
            if s.rig is not None:
                VT(s.rig)
            return True
    except Exception as e:
        print("FSKR mouth group:", e)
    return False


def groups_fresh_all():
    """열려 있는 파일의 모든 입 노드 그룹을 지금 버전으로."""
    n = 0
    try:
        for sc in bpy.data.scenes:
            s = getattr(sc, "fskr", None)
            if s is None or s.rig is None:
                continue
            for it in s.atlases:
                if AT.is_morph(it) and it.mver >= 1 and len(it.msets):
                    drop_extras(s, it)
                    if bpy.data.node_groups.get(group_name(it)) is not None:
                        n += int(group_fresh(s, it))
    except Exception as e:
        print("FSKR mouth groups:", e)
    return n


def mats_fresh_all():
    """입꼬리 노드가 없는 얼굴 머티리얼을 한 번 다시 만든다 (예전 파일)."""
    n = 0
    try:
        from . import eye as EY
        for sc in bpy.data.scenes:
            s = getattr(sc, "fskr", None)
            if s is None or s.rig is None:
                continue
            for st in mats_need_bend(s):
                EY.eye_build(s, st)
                n += 1
    except Exception as e:
        print("FSKR mouth materials:", e)
    return n


def _fresh_tick():
    groups_fresh_all()
    mats_fresh_all()
    return None


def ex_set(rig, it, idx, key=None):
    """추가 입 고르기 (-1 = 없음). 고를 수 없는 칸이면 없음으로."""
    tk_flush()
    try:
        group_fresh(bpy.context.scene.fskr, it)
    except Exception:
        _quiet()
    ensure_props(rig, it)
    if idx not in ex_allowed(it):
        idx = -1
    PV(rig)[prop_ex(it)] = int(idx)
    if key is None:
        key = AT._autokey_on(it)
    if key:
        AT._key(rig, prop_ex(it))
    try:
        VT(rig)
        ob = bpy.data.objects.get(it.target)
        if ob is not None:
            ob.update_tag()
    except Exception:
        _quiet()


def key_props(it):
    return [prop_set(it), prop_ex(it), prop_bend(it)] + \
        [prop(it, k) for k in keys(it)[1:]]


def ensure_props(rig, it):
    if rig is None:
        return
    for k in keys(it)[1:]:
        p = prop(it, k)
        if p not in PV(rig).keys():
            PV(rig)[p] = 0.0
        elif not isinstance(PV(rig)[p], float):
            PV(rig)[p] = float(PV(rig)[p])
        try:
            PV(rig).id_properties_ui(p).update(
                min=0.0, max=1.0, soft_min=0.0, soft_max=1.0, default=0.0,
                description="%s: %s" % (it.name, label(it, k)))
        except Exception:
            _quiet()
    open_ensure(rig, it)
    rest_ensure(rig, it)
    p = prop_bend(it)
    if p not in PV(rig).keys():
        PV(rig)[p] = 0.0
        try:
            PV(rig).id_properties_ui(p).update(
                min=-1.0, max=1.0, soft_min=-1.0, soft_max=1.0, default=0.0,
                description="%s: mouth corners (-1 down, +1 up)" % it.name)
        except Exception:
            _quiet()
    p = prop_ex(it)
    if p not in PV(rig).keys():
        PV(rig)[p] = -1
        try:
            PV(rig).id_properties_ui(p).update(
                min=-1, max=4096, step=1, default=-1,
                description="%s: extra mouth cell (-1 = none)" % it.name)
        except Exception:
            _quiet()
    p = prop_set(it)
    n = max(1, len(it.msets))
    if p not in PV(rig).keys():
        PV(rig)[p] = 0
    try:
        PV(rig).id_properties_ui(p).update(min=0, max=n - 1, soft_min=0,
                                       soft_max=n - 1, step=1, default=0)
    except Exception:
        _quiet()


def set_now(rig, it):
    try:
        v = int(round(float(PV(rig).get(prop_set(it), 0))))
    except Exception:
        v = 0
    return max(0, min(len(it.msets) - 1, v))


# ------------------------------------------------------------------
# 세트 · 칸
# ------------------------------------------------------------------

def slot(ms, k):
    return next((sl for sl in ms.slots if sl.key == k), None)


def sync_slots(it):
    """모든 세트가 같은 칸 목록(닫힘·모음·추가 입)을 갖도록 맞춘다."""
    ks = keys(it)
    for ms in it.msets:
        have = [sl.key for sl in ms.slots]
        for i in range(len(ms.slots) - 1, -1, -1):
            if ms.slots[i].key not in ks:
                ms.slots.remove(i)
        for k in ks:
            if k not in have:
                ms.slots.add().key = k
        for want, k in enumerate(ks):      # 순서도 맞춤
            cur = next(i for i, sl in enumerate(ms.slots) if sl.key == k)
            if cur != want:
                ms.slots.move(cur, want)


def ensure_sets(it, base=None):
    """세트가 하나도 없으면 기본 세트를 만든다. base = 닫힘에 넣을 칸."""
    made = False
    if not len(it.msets):
        ms = it.msets.add()
        ms.name = _tr("기본")
        made = True
    sync_slots(it)
    if made and base is not None:
        sl = slot(it.msets[0], "N")
        if sl is not None and min(sl.cell) < 0:
            sl["cell"] = (int(base[0]), int(base[1]))
    return made


def _ok(it, cell):
    r, c = int(cell[0]), int(cell[1])
    return 0 <= r < int(it.rows) and 0 <= c < int(it.cols)


def resolve(it, si, k):
    """세트 si 의 칸 k 가 실제로 쓸 (칸 슬롯, 세트 번호). 비어 있으면 대신할 것."""
    ms = it.msets[si]
    sl = slot(ms, k)
    if sl is not None and _ok(it, sl.cell):
        return sl
    if si > 0:        # 다른 세트의 빈 모음 = 기본 세트의 같은 모음
        s0 = slot(it.msets[0], k)
        if k != "N" and s0 is not None and _ok(it, s0.cell):
            return s0
    n = slot(ms, "N")
    if n is not None and _ok(it, n.cell):
        return n
    if si > 0:
        return resolve(it, 0, k)
    return None


def set_for_cell(it, r, c):
    """닫힌 입이 (r, c) 인 세트 번호 (없으면 0). 예전 프리셋의 입 칸 → 세트."""
    for i, ms in enumerate(it.msets):
        n = slot(ms, "N")
        if n is not None and tuple(n.cell) == (int(r), int(c)):
            return i
    return 0


# ------------------------------------------------------------------
# 그림 영역 재기
# ------------------------------------------------------------------

_ALPHA = {}     # 이미지 이름 -> (크기, 불투명 여부 배열)


def _alpha(img):
    import numpy as np
    w, h = int(img.size[0]), int(img.size[1])
    if w <= 0 or h <= 0:
        return None
    hit = _ALPHA.get(img.name)
    if hit is not None and hit[0] == (w, h):
        return hit[1]
    try:
        buf = AT.pixels_full(img)
    except Exception:
        return None
    a = buf[..., 3] > 0.25
    buf = None
    _ALPHA[img.name] = ((w, h), a)
    return a


_MEAS = {}


def measure_cell(it, r, c):
    """measure_cell_raw 의 결과를 기억해 둔 것 (같은 칸을 매번 다시 재지 않게)."""
    img = bpy.data.images.get(it.image)
    key = (it.image, tuple(img.size) if img is not None else (0, 0),
           int(it.cols), int(it.rows), int(r), int(c))
    if key in _MEAS:
        return _MEAS[key]
    v = measure_cell_raw(it, r, c)
    if img is not None and img.size[0] > 0:
        _MEAS[key] = v
    return v


def measure_cell_raw(it, r, c):
    """칸 (r, c) 안에서 그림이 차지하는 영역 (중심 x, y, 폭, 높이), 칸 = 1.

    y 는 아래가 0. 그림이 없거나 이미지를 못 읽으면 None.
    흩어진 점 몇 개(지우다 남은 찌꺼기)는 영역에서 뺀다.
    """
    import numpy as np
    img = bpy.data.images.get(it.image)
    if img is None:
        return None
    a = _alpha(img)
    if a is None:
        return None
    h, w = a.shape
    cols, rows = max(1, int(it.cols)), max(1, int(it.rows))
    x0, x1 = int(round(c * w / cols)), int(round((c + 1) * w / cols))
    y1, y0 = h - int(round(r * h / rows)), h - int(round((r + 1) * h / rows))
    sub = a[y0:y1, x0:x1]
    if sub.size == 0 or not sub.any():
        return None
    cx, cy = sub.sum(axis=0), sub.sum(axis=1)
    tx, ty = max(2.0, 0.05 * cx.max()), max(2.0, 0.05 * cy.max())
    xs, ys = np.where(cx >= tx)[0], np.where(cy >= ty)[0]
    if not len(xs) or not len(ys):
        return None
    cw, ch = float(x1 - x0), float(y1 - y0)
    u0, u1 = xs[0] / cw, (xs[-1] + 1) / cw
    v0, v1 = ys[0] / ch, (ys[-1] + 1) / ch
    return ((u0 + u1) / 2, (v0 + v1) / 2, u1 - u0, v1 - v0)


def measure(it, force=False):
    """모든 칸 슬롯의 그림 영역을 잰다. 하나라도 쟀으면 True."""
    if force:
        _ALPHA.pop(it.image, None)
    done = False
    for ms in it.msets:
        for sl in ms.slots:
            if not _ok(it, sl.cell):
                continue
            b = measure_cell(it, sl.cell[0], sl.cell[1])
            if b is not None:
                sl.box = b
                done = True
    return done


def _box(sl):
    """칸 슬롯의 영역 + 미세 조정 → (bx, by, bw, bh)."""
    bx, by, bw, bh = (float(v) for v in sl.box)
    if bw <= 1e-4 or bh <= 1e-4:
        bx, by, bw, bh = 0.5, 0.5, 0.5, 0.5
    return (bx + sl.px / 100.0, by + sl.py / 100.0,
            bw * sl.sx / 100.0, bh * sl.sy / 100.0)


def consts(it):
    """[세트][칸 키] → (칸 오프셋 u, v, 그림 중심 x, y, 그림 폭, 높이 = 원본,
    놓일 중심 x, y, 놓일 폭, 높이 = 미세 조정 포함)."""
    cols, rows = max(1, int(it.cols)), max(1, int(it.rows))
    out = []
    for si in range(len(it.msets)):
        d = {}
        for k in keys(it):
            sl = resolve(it, si, k)
            if sl is None:
                d[k] = (0.0, 0.0, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5)
                continue
            r, c = int(sl.cell[0]), int(sl.cell[1])
            sx, sy, sw, sh = (float(v) for v in sl.box)
            if sw <= 1e-4 or sh <= 1e-4:
                sx, sy, sw, sh = 0.5, 0.5, 0.5, 0.5
            d[k] = (c / cols, -r / rows, sx, sy, sw, sh) + _box(sl)
        out.append(d)
    return out


# ------------------------------------------------------------------
# 노드 그룹
# ------------------------------------------------------------------

def group_name(it):
    return GROUP_PREFIX + it.uid


def _ex_tw_all(it):
    try:
        d = json.loads(it.get("mex_tw", "") or "{}")
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


_TW_DEF = (100.0, 100.0, 0.0, 0.0, 1.0, 0.0, 30.0, 1.0)
# 가로%, 세로%, 좌우, 상하, 같이, 말할 때 뻐끔(0/1), 다문 높이%, 고정(0 위·1 가운데·2 아래)


def ex_tw(it, idx):
    """추가 입 칸 하나의 설정 (_TW_DEF 순서).
    따로 맞춘 적이 없는 칸은 1.0.289에서 넣어 둔 공통값(있으면)을 따른다."""
    v = _ex_tw_all(it).get(str(int(idx)))
    if isinstance(v, list) and len(v) >= 5:
        out = [float(x) for x in v[:8]]
        return tuple(out + list(_TW_DEF[len(out):]))
    try:
        return (float(it.get("mex_sx", 100.0)), float(it.get("mex_sy", 100.0)),
                float(it.get("mex_px", 0.0)), float(it.get("mex_py", 0.0)),
                1.0 if it.get("mex_lock", 1) else 0.0) + _TW_DEF[5:]
    except Exception:
        return _TW_DEF


def ex_tw_set(it, idx, k, val):
    d = _ex_tw_all(it)
    v = list(ex_tw(it, idx))
    v[k] = float(val)
    if v[4] >= 0.5 and k == 0:
        v[1] = v[0]                      # 같이: 세로도 가로 값으로
    d[str(int(idx))] = [round(x, 3) for x in v]
    it["mex_tw"] = json.dumps(d)
    if k in (0, 1, 2, 3, 4, 6, 7) and _tk_live(it, idx):
        return          # 끄는 동안은 숫자만 넘기고, 손을 떼면 한 번에 적어 넣음
    on_change(it, bpy.context)


def open_now(rig, it):
    """지금 추가 입 벌림 (0 다묾 ~ 1 다 벌림). 모음 값과는 상관없는 따로 있는
    값이다 (1.0.361 부터). 아직 없으면 1."""
    try:
        return max(0.0, min(1.0, float(PV(rig)[prop_open(it)])))
    except Exception:
        return 1.0


def open_vals(rig, it, t):
    """벌림을 t로 맞춘 값 {OPEN: t}. 모음 값은 건드리지 않는다."""
    return {OPEN: round(max(0.0, min(1.0, float(t))), 4)}


def ex_size_get(it, idx, k):
    """추가 입 크기 % (k: 0 가로, 1 세로). '같이'가 켜져 있으면 세로 = 가로."""
    tw = ex_tw(it, idx)
    return float(tw[0] if (k == 0 or tw[4] >= 0.5) else tw[1])


def ex_size_set(it, idx, k, val):
    """세로만 따로 바꾸면 '같이'를 풀고 세로 값을 씀."""
    val = max(5.0, min(400.0, float(val)))
    if k == 1 and ex_tw(it, idx)[4] >= 0.5:
        d = _ex_tw_all(it)
        v = list(ex_tw(it, idx))
        v[4] = 0.0
        v[1] = v[0]
        d[str(int(idx))] = [round(x, 3) for x in v]
        it["mex_tw"] = json.dumps(d)
    ex_tw_set(it, idx, k, val)


def ex_size_both(it, idx, val):
    """가로·세로를 한꺼번에: 가로를 val로 맞추고 세로는 같은 비율로 따라감."""
    tw = list(ex_tw(it, idx))
    val = max(5.0, min(400.0, float(val)))
    old = max(5.0, tw[0])
    sy = tw[0] if tw[4] >= 0.5 else tw[1]
    tw[0] = val
    tw[1] = max(5.0, min(400.0, sy * val / old))
    ex_tw_put(it, idx, tw)


def pos_mul(it):
    """입 위치 패드 배율 (패드 끝까지 밀었을 때 = MPOS_R × 배율)."""
    try:
        return max(0.2, min(5.0, float(it.get("mpos_mul", 1.0))))
    except Exception:
        return 1.0


def ex_tw_put(it, idx, tup):
    """추가 입 설정을 통째로 되돌림 (끌다가 취소할 때)."""
    d = _ex_tw_all(it)
    d[str(int(idx))] = [round(float(x), 3) for x in tup]
    it["mex_tw"] = json.dumps(d)
    if not _tk_live(it, idx):
        on_change(it, bpy.context)


_TK = {}            # 시트 uid -> 마지막으로 끈 시각 (손 떼면 노드에 적어 넣음)


def _tk_live(it, idx):
    """다문 높이·고정할 곳의 값을 캔버스 속성으로 바로 넘김. 못 하면 False."""
    import time
    ng = bpy.data.node_groups.get(group_name(it))
    if ng is None or "LT_tkrx" not in ng.nodes or \
            "LT_tkbx" not in ng.nodes:
        return False
    obs = _live_obs(it)
    if not obs:
        return False
    k9, d9 = ex_talk(it, idx)
    xp9 = ex_place(it, idx)
    for ob in obs:
        ob[live_name(it, "tkrx")] = float(xp9[2])
        ob[live_name(it, "tkry")] = float(xp9[3])
        ob[live_name(it, "tkbx")] = float(xp9[0])      # 놓일 중심 (좌우 · 상하)
        ob[live_name(it, "tkby")] = float(xp9[1])
        ob[live_name(it, "tkk")] = float(k9)
        ob[live_name(it, "tkd")] = float(d9)
        ob[live_name(it, "tkon")] = 1.0
        ob.update_tag()
    _TK[it.uid] = time.time()
    if not bpy.app.timers.is_registered(_tk_tick):
        bpy.app.timers.register(_tk_tick, first_interval=0.25)
    return True


def tk_flush(uid=None):
    """끌던 값을 노드에 적어 넣고 '끄는 중' 표시를 끔."""
    try:
        s = bpy.context.scene.fskr
    except Exception:
        return
    for u in ([uid] if uid else list(_TK)):
        if _TK.pop(u, None) is None:
            continue
        it = AT._find(s, u)
        if it is None:
            continue
        try:
            refresh(s, it)
        except Exception as e:
            print("FSKR mouth tk flush:", e)
        for ob in _live_obs(it):
            if float(ob.get(live_name(it, "tkon"), 0.0)) > 0.5:
                ob[live_name(it, "tkon")] = 0.0
                ob.update_tag()


def _tk_tick():
    import time
    now = time.time()
    for u, t in list(_TK.items()):
        if now - t > 0.35:
            tk_flush(u)
    return 0.15 if _TK else None


def ex_talk(it, idx):
    """추가 입 칸의 '말할 때 세로로 뻐끔' 상수 → (K, D).
    세로 배율 f = 1 - K·(1 - 벌림),  놓일 중심 y += D·(1 - f)."""
    tw = ex_tw(it, idx)
    # 1.0.360: 추가 입은 언제나 '열림'만큼 세로로 벌어진다. (예전에는 입마다
    # '말할 때 세로로 뻐끔'을 켜야 했다: tw[5]. 그 설정은 없앴고 값은 무시한다.)
    closed = max(0.02, min(1.0, tw[6] / 100.0))
    sy = max(5.0, tw[0] if tw[4] >= 0.5 else tw[1]) / 100.0
    cols = max(1, int(it.cols))
    anc = 0.5
    try:
        bx = measure_cell(it, int(idx) // cols, int(idx) % cols)
        if bx is not None:
            cy, h = float(bx[1]), float(bx[3])
            anc = (cy + h / 2, cy, cy - h / 2)[int(round(tw[7])) % 3]
    except Exception:
        _quiet()
    return (1.0 - closed, (anc - 0.5) * sy)


def ex_place(it, idx):
    """추가 입 칸의 배치 → (놓일 중심 x, y, 배율 역수 x, y)."""
    sx, sy, px, py, lock = ex_tw(it, idx)[:5]
    sx = max(5.0, sx)
    sy = sx if lock >= 0.5 else max(5.0, sy)
    return (0.5 + px / 100.0, 0.5 + py / 100.0, 100.0 / sx, 100.0 / sy)


# '닫힐 때 납작하게' 가 걸리는 폭: 입 열림 시작 ~ 입 열림 시작 + 이 값
_FLAT_BAND = 0.15


def _sig(s, it):
    return json.dumps([16, consts(it), keys(it), float(it.mthr),
                       float(getattr(it, "mflat", 0.85)),
                       [ex_place(it, i9) + ex_talk(it, i9)
                        for i9 in ex_allowed(it)], prop_bend(it),
                       prop_set(it), [prop(it, k) for k in keys(it)[1:]],
                       s.rig.name if s.rig else ""])


_CF = (("ofs", 0, 2), ("sc", 2, 4), ("ss", 4, 6), ("bc", 6, 8), ("bs", 8, 10))


def _topo(s, it, cs=None):
    """노드 구조를 정하는 것만 (값은 빼고): 이게 같으면 숫자만 고쳐 쓴다."""
    cs = consts(it) if cs is None else cs
    ks = keys(it)
    same = [[[cs[si][k][lo:hi] == cs[0][k][lo:hi] for _f, lo, hi in _CF]
             for k in ks] for si in range(1, len(cs))]
    return json.dumps([16, ks, len(cs), prop_set(it), prop_ex(it),
                       list(ex_allowed(it)),
                       int(it.cols), int(it.rows),
                       [prop(it, k) for k in ks[1:]],
                       s.rig.name if s.rig else "", same])


def _values_only(s, it, ng):
    """구조가 그대로면 상수 노드의 숫자만 바꿈 (셰이더를 다시 안 만듦)."""
    cs = consts(it)
    if ng.get("fskr_topo", "") != _topo(s, it, cs):
        return False
    N = ng.nodes
    for si in range(len(cs)):
        for k, tup in cs[si].items():
            for f, lo, hi in _CF:
                n = N.get("C_%d_%s_%s" % (si, k, f))
                if n is None:
                    continue
                v = tup[lo:hi] + (0.0,) * (3 - (hi - lo))
                for i in range(3):
                    if abs(n.inputs[i].default_value - float(v[i])) > 1e-9:
                        n.inputs[i].default_value = float(v[i])
    for i9 in ex_allowed(it):
        xp = ex_place(it, i9)
        tk9 = ex_talk(it, i9)
        for nm9, v9 in (("EXC_%d_bc" % i9, (xp[0], xp[1], 0.0)),
                        ("EXC_%d_rt" % i9, (xp[2], xp[3], 1.0)),
                        ("EXC_%d_tk" % i9, (tk9[0], tk9[1], 0.0))):
            n = N.get(nm9)
            if n is None:
                return False
            for i in range(3):
                if abs(n.inputs[i].default_value - v9[i]) > 1e-9:
                    n.inputs[i].default_value = v9[i]
    t = N.get("Threshold")
    if t is None:
        return False
    if abs(t.outputs[0].default_value - float(it.mthr)) > 1e-9:
        t.outputs[0].default_value = float(it.mthr)
    fl = N.get("Flat")
    if fl is None:
        return False
    if abs(fl.outputs[0].default_value
           - float(getattr(it, "mflat", 0.85))) > 1e-9:
        fl.outputs[0].default_value = float(getattr(it, "mflat", 0.85))
    ng["fskr_sig"] = _sig(s, it)
    return True


def group(s, it):
    """이 입의 크기 보간 노드 그룹 (없거나 설정이 바뀌었으면 다시 만듦)."""
    ng = bpy.data.node_groups.get(group_name(it))
    if ng is None or ng.get("fskr_sig", "") != _sig(s, it):
        ng = group_build(s, it)
    return ng


def _drive(sock, rig, expr, pname):
    try:
        sock.driver_remove("default_value")
    except Exception:
        _quiet()
    fc = sock.driver_add("default_value")
    d = fc.driver
    d.type = 'SCRIPTED'
    for v in list(d.variables):
        d.variables.remove(v)
    v = d.variables.new()
    v.name = "v"
    v.type = 'SINGLE_PROP'
    t = v.targets[0]
    t.id_type = 'OBJECT'
    t.id = VID(rig, '["%s"]' % pname)
    t.data_path = '["%s"]' % pname
    d.expression = expr
    return fc


def group_build(s, it):
    ng = _group_build(s, it)
    try:        # 값이 바뀔 때 셰이더가 다시 컴파일되지 않게 (eye.defold_tree)
        from . import eye as EY
        EY.defold_tree(ng)
    except Exception as e:
        print("FSKR mouth group defold:", e)
    return ng


def _group_build(s, it):
    """출력:
      Ofs    보여 줄 칸의 UV 오프셋
      TopC   보여 줄 그림의 원래 중심 (칸 안)
      Ratio  원래 크기 ÷ 놓일 크기
      BoxC   놓일 중심
    머티리얼에서: 샘플 좌표 = TopC + (파츠 좌표 − BoxC) × Ratio
    """
    rig = s.rig
    if it.mver < 1:
        # 아직 새 방식으로 안 옮긴 입(예전 시퀀스 포함)은 여기서 먼저 옮김
        try:
            migrate_item(s, it)
        except Exception as e:
            print("FSKR mouth migrate:", e)
    ensure_sets(it)
    if rig is not None:
        ensure_props(rig, it)
    name = group_name(it)
    ng = bpy.data.node_groups.get(name)
    if ng is not None and len(ng.nodes):
        try:
            if _values_only(s, it, ng):
                return ng
        except Exception as e:
            print("FSKR mouth values:", e)
    if ng is None:
        ng = bpy.data.node_groups.new(name, 'ShaderNodeTree')
    if ng.animation_data is not None:
        for fc in list(ng.animation_data.drivers):
            ng.animation_data.drivers.remove(fc)
    from . import warm as _WN
    _WN.note()        # 노드를 새로 짬 → 그려지기 전에 셰이더 준비
    ng.nodes.clear()
    have = {i.name for i in ng.interface.items_tree
            if getattr(i, "in_out", None) == 'OUTPUT'}
    for nm in ("Ofs", "TopC", "Ratio", "BoxC"):
        if nm not in have:
            ng.interface.new_socket(nm, in_out='OUTPUT',
                                    socket_type='NodeSocketVector')
    if "Bend" not in have:
        ng.interface.new_socket("Bend", in_out='OUTPUT',
                                socket_type='NodeSocketFloat')
    N, Lk = ng.nodes, ng.links
    pos = [0, 0]

    def node(t, **kw):
        n = N.new(t)
        n.location = (pos[0], pos[1])
        pos[1] -= 140
        if pos[1] < -2400:
            pos[0] += 220
            pos[1] = 0
        for k, v in kw.items():
            setattr(n, k, v)
        return n

    def vec(v):
        n = node("ShaderNodeCombineXYZ")
        for i in range(3):
            n.inputs[i].default_value = float(v[i])
        return n.outputs[0]

    def math(op, a, b=None):
        n = node("ShaderNodeMath", operation=op)
        for i, x in enumerate((a, b)):
            if x is None:
                continue
            if isinstance(x, (int, float)):
                n.inputs[i].default_value = float(x)
            else:
                Lk.new(x, n.inputs[i])
        return n.outputs[0]

    def vmath(op, a, b=None, scale=None):
        n = node("ShaderNodeVectorMath", operation=op)
        Lk.new(a, n.inputs[0])
        if b is not None:
            Lk.new(b, n.inputs[1])
        if scale is not None:
            if isinstance(scale, (int, float)):
                n.inputs[3].default_value = float(scale)
            else:
                Lk.new(scale, n.inputs[3])
        return n.outputs[0]

    def vmix(a, b, fac):
        n = node("ShaderNodeMix", data_type='VECTOR')
        n.clamp_factor = True
        ins = [i for i in n.inputs if i.enabled]
        fi = next(i for i in ins if i.type == 'VALUE')
        vi = [i for i in ins if i.type == 'VECTOR']
        Lk.new(fac, fi)
        Lk.new(a, vi[0])
        Lk.new(b, vi[1])
        return next(o for o in n.outputs if o.enabled)

    cs = consts(it)
    ks = keys(it)
    nsets = len(cs)
    # 세트 번호 (정수 리그 값)
    setv = None
    if nsets > 1 and rig is not None:
        sv = node("ShaderNodeValue")
        sv.name = sv.label = "Set"
        _drive(sv.outputs[0], rig, "min(max(floor(v+0.5),0),%d)" % (nsets - 1),
               prop_set(it))
        setv = sv.outputs[0]
    is_set = {}
    for si in range(1, nsets):
        if setv is not None:
            is_set[si] = math('COMPARE', setv, float(si))
            is_set[si].node.inputs[2].default_value = 0.25

    # 칸마다 세 벡터: P = (칸 u, 칸 v, 0) · S = (그림 중심 x, y, 0 / 폭, 높이)
    def cvec(k, lo, hi):
        """세트에 따라 고른 상수 벡터 (값 인덱스 lo..hi)."""
        fname = next(f for f, a, b in _CF if (a, b) == (lo, hi))

        def pick(si):
            v = cs[si][k][lo:hi] + (0.0,) * (3 - (hi - lo))
            o = vec(v)
            o.node.name = "C_%d_%s_%s" % (si, k, fname)
            return o
        out = pick(0)
        for si in range(1, nsets):
            if si in is_set and cs[si][k][lo:hi] != cs[0][k][lo:hi]:
                out = vmix(out, pick(si), is_set[si])
        return out

    C = {k: dict(ofs=cvec(k, 0, 2), sc=cvec(k, 2, 4), ss=cvec(k, 4, 6),
                 bc=cvec(k, 6, 8), bs=cvec(k, 8, 10)) for k in ks}

    # 슬라이더 값
    W = {}
    for k in ks[1:]:
        vn = node("ShaderNodeValue")
        vn.name = vn.label = "W_" + k
        if rig is not None:
            _drive(vn.outputs[0], rig, "min(max(v,0),1)", prop(it, k))
        W[k] = vn.outputs[0]
    # 뷰포트 손잡이를 끄는 동안: 리그 값을 기다리지 않고 여기 값(L_*)을 바로 씀
    # (리그를 건드리면 캐릭터 전체가 다시 계산돼서 끌 때마다 버벅임)
    # 값은 노드가 아니라 캔버스 오브젝트의 커스텀 프로퍼티에서 읽음: 노드 값을
    # 고치면 머티리얼 전체가 다시 평가되지만, 오브젝트 속성은 숫자만 넘어감
    live = node("ShaderNodeAttribute")
    live.name = live.label = "Live"
    live.attribute_type = 'OBJECT'
    live.attribute_name = live_name(it, "on")
    for k in ks[1:]:
        ln = node("ShaderNodeAttribute")
        ln.name = ln.label = "L_" + k
        ln.attribute_type = 'OBJECT'
        ln.attribute_name = live_name(it, k)
        d9 = math('SUBTRACT', ln.outputs["Fac"], W[k])
        W[k] = math('MULTIPLY_ADD', d9, live.outputs["Fac"])
        Lk.new(ng.nodes["W_" + k].outputs[0], W[k].node.inputs[2])
    # 추가 입 벌림: 모음과는 따로 있는 값 (끄는 동안에는 L_OPEN)
    on9 = node("ShaderNodeValue")
    on9.name = on9.label = "W_" + OPEN
    on9.outputs[0].default_value = 1.0
    if rig is not None:
        _drive(on9.outputs[0], rig, "min(max(v,0),1)", open_ensure(rig, it))
    lo9 = node("ShaderNodeAttribute")
    lo9.name = lo9.label = "L_" + OPEN
    lo9.attribute_type = 'OBJECT'
    lo9.attribute_name = live_name(it, OPEN)
    W_open = math('MULTIPLY_ADD', math('SUBTRACT', lo9.outputs["Fac"],
                                       on9.outputs[0]), live.outputs["Fac"])
    Lk.new(on9.outputs[0], W_open.node.inputs[2])
    thr = node("ShaderNodeValue")
    thr.name = thr.label = "Threshold"
    thr.outputs[0].default_value = float(it.mthr)
    flat = node("ShaderNodeValue")
    flat.name = flat.label = "Flat"
    flat.outputs[0].default_value = float(getattr(it, "mflat", 0.85))

    if not W:
        best = None
    else:
        tot = None
        for k in ks[1:]:
            tot = W[k] if tot is None else math('ADD', tot, W[k])
        c0 = math('MAXIMUM', math('SUBTRACT', 1.0, tot), 0.0)
        norm = math('MAXIMUM', math('ADD', c0, tot), 1e-4)
        # 놓일 영역 = 가중 평균
        bc = vmath('SCALE', C["N"]["bc"], scale=c0)
        bs = vmath('SCALE', C["N"]["bs"], scale=c0)
        for k in ks[1:]:
            bc = vmath('ADD', bc, vmath('SCALE', C[k]["bc"], scale=W[k]))
            bs = vmath('ADD', bs, vmath('SCALE', C[k]["bs"], scale=W[k]))
        inv = math('DIVIDE', 1.0, norm)
        bc = vmath('SCALE', bc, scale=inv)
        bs = vmath('SCALE', bs, scale=inv)
        # 값이 가장 큰 입
        k0 = ks[1]
        best = W[k0]
        top = {f: C[k0][f] for f in ("ofs", "sc", "ss")}
        for k in ks[2:]:
            gt = math('GREATER_THAN', W[k], best)
            for f in top:
                top[f] = vmix(top[f], C[k][f], gt)
            best = math('MAXIMUM', best, W[k])
        talk = math('GREATER_THAN', best, math('SUBTRACT', thr.outputs[0],
                                               1e-5))

    # 추가 입 (시트에서 바로 고른 칸): 고르면 A·I·U·E·O보다 먼저 보임
    exn = node("ShaderNodeValue")
    exn.name = exn.label = "Ex"
    exn.outputs[0].default_value = -1.0
    if rig is not None:
        _drive(exn.outputs[0], rig, "v", prop_ex(it))
    ex_on = math('GREATER_THAN', exn.outputs[0], -0.5)
    # 상태 입: 추가 입을 고른 채로 벌림이 '입 열림 시작' 이하이면, 세로로 눌린
    # 입 대신 따로 정해 둔 칸(Rest)을 제 크기로 보여 준다
    rsn = node("ShaderNodeValue")
    rsn.name = rsn.label = "Rest"
    rsn.outputs[0].default_value = -1.0
    if rig is not None:
        _drive(rsn.outputs[0], rig, "v", rest_ensure(rig, it))
    # A·I·U·E·O 로 말할 때(추가 입을 안 골랐을 때)도: 모음이 전부 '입 열림 시작'
    # 아래로 내려가 입을 다물면 닫힘 그림 대신 상태 입이 나온다
    cl_ex = math('MULTIPLY', ex_on, math(
        'LESS_THAN', W_open, math('ADD', thr.outputs[0], 1e-5)))
    cl_vw = math('SUBTRACT', 1.0, ex_on)
    if best is not None:
        cl_vw = math('MULTIPLY', cl_vw, math('SUBTRACT', 1.0, talk))
    is_rest = math('MULTIPLY', math('GREATER_THAN', rsn.outputs[0], -0.5),
                   math('MAXIMUM', cl_ex, cl_vw))
    is_rest.node.name = is_rest.node.label = "RestOn"
    ex_use = math('MAXIMUM', ex_on, is_rest)   # 추가 입 쪽 그림을 쓰는가
    ex_idx = math('ADD', exn.outputs[0], math('MULTIPLY', math(
        'SUBTRACT', rsn.outputs[0], exn.outputs[0]), is_rest))
    ncol, nrow = max(1, int(it.cols)), max(1, int(it.rows))
    ex_r = math('FLOOR', math('DIVIDE', math('ADD', ex_idx, 0.25),
                              float(ncol)))
    ex_c = math('SUBTRACT', ex_idx, math('MULTIPLY', ex_r,
                                         float(ncol)))
    ex_cmb = node("ShaderNodeCombineXYZ")
    Lk.new(math('DIVIDE', ex_c, float(ncol)), ex_cmb.inputs[0])
    Lk.new(math('DIVIDE', math('MULTIPLY', ex_r, -1.0), float(nrow)),
           ex_cmb.inputs[1])
    # 추가 입 전용 위치·크기 (닫힘·A·I·U·E·O에는 안 먹음)
    # 칸마다 따로: 지금 고른 칸 번호와 같은 줄의 값을 고름
    ex_half = vec((0.5, 0.5, 0.0))
    ex_bc = vec((0.5, 0.5, 0.0))
    ex_one = vec((1.0, 1.0, 1.0))
    ex_tk = vec((0.0, 0.0, 0.0))
    for i9 in ex_allowed(it):
        xp = ex_place(it, i9)
        tk9 = ex_talk(it, i9)
        cb = vec((xp[0], xp[1], 0.0))
        cb.node.name = "EXC_%d_bc" % i9
        cr = vec((xp[2], xp[3], 1.0))
        cr.node.name = "EXC_%d_rt" % i9
        ck = vec((tk9[0], tk9[1], 0.0))
        ck.node.name = "EXC_%d_tk" % i9
        is9 = math('COMPARE', ex_idx, float(i9))
        is9.node.inputs[2].default_value = 0.25
        ex_bc = vmix(ex_bc, cb, is9)
        ex_one = vmix(ex_one, cr, is9)
        ex_tk = vmix(ex_tk, ck, is9)
    # '다문 높이'·'고정할 곳'을 끄는 동안: 노드 숫자를 고치면 머티리얼이 통째로
    # 다시 평가돼서 버벅이므로, 캔버스 오브젝트 속성(LT_*)으로 바로 받음
    lt_on = node("ShaderNodeAttribute")
    lt_on.name = lt_on.label = "LT_on"
    lt_on.attribute_type = 'OBJECT'
    lt_on.attribute_name = live_name(it, "tkon")
    lt_c = node("ShaderNodeCombineXYZ")
    for i8, k8 in enumerate(("tkk", "tkd")):
        la = node("ShaderNodeAttribute")
        la.name = la.label = "LT_" + k8
        la.attribute_type = 'OBJECT'
        la.attribute_name = live_name(it, k8)
        Lk.new(la.outputs["Fac"], lt_c.inputs[i8])
    ex_tk = vmix(ex_tk, lt_c.outputs[0], lt_on.outputs["Fac"])
    lt_r = node("ShaderNodeCombineXYZ")          # 크기 (배율 역수 x, y)
    lt_r.inputs[2].default_value = 1.0
    for i8, k8 in enumerate(("tkrx", "tkry")):
        la = node("ShaderNodeAttribute")
        la.name = la.label = "LT_" + k8
        la.attribute_type = 'OBJECT'
        la.attribute_name = live_name(it, k8)
        Lk.new(la.outputs["Fac"], lt_r.inputs[i8])
    ex_one = vmix(ex_one, lt_r.outputs[0], lt_on.outputs["Fac"])
    # 위치(놓일 중심)도 끄는 동안에는 캔버스 속성으로 바로 받음: 노드 숫자를 고치면
    # 마우스가 움직일 때마다 머티리얼이 통째로 다시 평가돼서 심하게 버벅였다
    lt_b = node("ShaderNodeCombineXYZ")
    for i8, k8 in enumerate(("tkbx", "tkby")):
        la = node("ShaderNodeAttribute")
        la.name = la.label = "LT_" + k8
        la.attribute_type = 'OBJECT'
        la.attribute_name = live_name(it, k8)
        Lk.new(la.outputs["Fac"], lt_b.inputs[i8])
    ex_bc = vmix(ex_bc, lt_b.outputs[0], lt_on.outputs["Fac"])
    # 추가 입은 세로로만 뻐끔: 벌림 = 따로 있는 값 (W_OPEN)
    #   f = 1 - K·(1 - 벌림),  세로 비율 ÷ f,  놓일 중심 y += D·(1 - f)
    if best is not None:
        tks = node("ShaderNodeSeparateXYZ")
        Lk.new(ex_tk, tks.inputs[0])
        omo = math('MULTIPLY', math('MAXIMUM', math(
            'SUBTRACT', 1.0, W_open), 0.0), math('SUBTRACT', 1.0, is_rest))
        f9 = math('MAXIMUM', math('SUBTRACT', 1.0,
                                  math('MULTIPLY', tks.outputs[0], omo)),
                  0.02)
        sc9 = node("ShaderNodeCombineXYZ")
        sc9.inputs[0].default_value = 1.0
        sc9.inputs[2].default_value = 1.0
        Lk.new(math('DIVIDE', 1.0, f9), sc9.inputs[1])
        ex_one = vmath('MULTIPLY', ex_one, sc9.outputs[0])
        sh9 = node("ShaderNodeCombineXYZ")
        Lk.new(math('MULTIPLY', tks.outputs[1], math('SUBTRACT', 1.0, f9)),
               sh9.inputs[1])
        ex_bc = vmath('ADD', ex_bc, sh9.outputs[0])

    def exmix(sock, alt):
        return vmix(sock, alt, ex_use)

    bn = node("ShaderNodeValue")
    bn.name = bn.label = "Bend"
    bn.outputs[0].default_value = 0.0
    if rig is not None:
        _drive(bn.outputs[0], rig, "min(max(v,-1),1)", prop_bend(it))
    lbn = node("ShaderNodeAttribute")       # 끄는 동안: 캔버스 값으로 바로
    lbn.name = lbn.label = "L_" + BEND
    lbn.attribute_type = 'OBJECT'
    lbn.attribute_name = live_name(it, BEND)
    bend9 = math('MULTIPLY_ADD', math('SUBTRACT', lbn.outputs["Fac"],
                                      bn.outputs[0]), live.outputs["Fac"])
    Lk.new(bn.outputs[0], bend9.node.inputs[2])
    go = node("NodeGroupOutput")
    Lk.new(bend9, go.inputs["Bend"])
    if best is None:
        Lk.new(exmix(C["N"]["ofs"], ex_cmb.outputs[0]), go.inputs["Ofs"])
        Lk.new(exmix(C["N"]["sc"], ex_half), go.inputs["TopC"])
        Lk.new(exmix(C["N"]["bc"], ex_bc), go.inputs["BoxC"])
        Lk.new(exmix(vmath('DIVIDE', C["N"]["ss"],
                           vmath('MAXIMUM', C["N"]["bs"],
                                 vec((1e-4, 1e-4, 1)))), ex_one),
               go.inputs["Ratio"])
    else:
        # 닫힌 입은 늘이지 않음: 열림 시작 값 아래에서는 닫힌 입 그대로
        f_ofs = vmix(C["N"]["ofs"], top["ofs"], talk)
        f_sc = vmix(C["N"]["sc"], top["sc"], talk)
        f_ss = vmix(C["N"]["ss"], top["ss"], talk)
        f_bc = vmix(C["N"]["bc"], bc, talk)
        f_bs = vmix(C["N"]["bs"], bs, talk)
        one = vec((0.0, 0.0, 1.0))        # z = 0/0 방지
        ratio = vmath('DIVIDE', vmath('ADD', f_ss, one),
                      vmath('MAXIMUM', vmath('ADD', f_bs, one),
                            vec((1e-4, 1e-4, 1.0))))
        # 닫힐 때 납작하게: 가장 큰 모음 값이 '입 열림 시작' 바로 위 (0.15 폭)
        # 에 있는 동안 모음 그림을 세로로 눌러 간다. 값이 '입 열림 시작' 에
        # 닿으면 거의 선처럼 얇아져 있어서, 닫힌 입 그림으로 바뀌는 순간이 눈에
        # 띄지 않는다 (누르지 않으면 납작한 타원 → 가는 선으로 툭 바뀜).
        tq = math('MINIMUM', math('MAXIMUM', math(
            'DIVIDE', math('SUBTRACT', best, thr.outputs[0]), _FLAT_BAND),
            0.0), 1.0)
        sq = math('MULTIPLY', math('MULTIPLY', tq, tq),
                  math('SUBTRACT', 3.0, math('MULTIPLY', tq, 2.0)))
        qy = math('SUBTRACT', 1.0, math('MULTIPLY', math(
            'MULTIPLY', flat.outputs[0], math('SUBTRACT', 1.0, sq)), talk))
        qv = node("ShaderNodeCombineXYZ")
        qv.inputs[0].default_value = 1.0
        qv.inputs[2].default_value = 1.0
        Lk.new(math('DIVIDE', 1.0, math('MAXIMUM', qy, 0.02)), qv.inputs[1])
        ratio = vmath('MULTIPLY', ratio, qv.outputs[0])
        Lk.new(exmix(f_ofs, ex_cmb.outputs[0]), go.inputs["Ofs"])
        Lk.new(exmix(f_sc, ex_half), go.inputs["TopC"])
        Lk.new(exmix(f_bc, ex_bc), go.inputs["BoxC"])
        Lk.new(exmix(ratio, ex_one), go.inputs["Ratio"])
    ng["fskr_sig"] = _sig(s, it)
    ng["fskr_topo"] = _topo(s, it, cs)
    return ng


def mat_nodes(s, it, nt, crd, x, y):
    """캔버스 머티리얼에 입 노드 그룹을 넣고 (샘플 좌표, 칸 오프셋) 소켓을 준다.

    crd: 파츠 좌표 (0~1, 반전 적용 뒤).
    """
    ng = group(s, it)
    g = nt.nodes.new("ShaderNodeGroup")
    g.node_tree = ng
    g.label = "Mouth: " + it.name
    g.location = (x - 420, y + 220)
    sub = nt.nodes.new("ShaderNodeVectorMath")
    sub.operation = 'SUBTRACT'
    sub.location = (x - 240, y + 220)
    mul = nt.nodes.new("ShaderNodeVectorMath")
    mul.operation = 'MULTIPLY'
    mul.location = (x - 120, y + 220)
    add = nt.nodes.new("ShaderNodeVectorMath")
    add.operation = 'ADD'
    add.location = (x, y + 220)
    nt.links.new(crd, sub.inputs[0])
    nt.links.new(g.outputs["BoxC"], sub.inputs[1])
    nt.links.new(sub.outputs[0], mul.inputs[0])
    nt.links.new(g.outputs["Ratio"], mul.inputs[1])
    nt.links.new(mul.outputs[0], add.inputs[0])
    nt.links.new(g.outputs["TopC"], add.inputs[1])
    # 입꼬리: 입 가운데는 그대로, 양 끝으로 갈수록 위아래로 휨 (포물선)
    #   샘플 y -= Bend · A · ((x - 놓일 중심 x) / W)²
    def mth(op, a, b, dx):
        n = nt.nodes.new("ShaderNodeMath")
        n.operation = op
        n.location = (x + dx, y + 400)
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = float(v)
            else:
                nt.links.new(v, n.inputs[i])
        return n.outputs[0]
    sp = nt.nodes.new("ShaderNodeSeparateXYZ")
    sp.location = (x - 240, y + 400)
    nt.links.new(sub.outputs[0], sp.inputs[0])
    nx = mth('DIVIDE', sp.outputs[0], BEND_W, -120)
    sq = mth('MULTIPLY', nx, nx, -60)
    dy = mth('MULTIPLY', mth('MULTIPLY', sq, g.outputs["Bend"], 0),
             -BEND_A, 60)
    cb = nt.nodes.new("ShaderNodeCombineXYZ")
    cb.location = (x + 120, y + 400)
    nt.links.new(dy, cb.inputs[1])
    ad2 = nt.nodes.new("ShaderNodeVectorMath")
    ad2.operation = 'ADD'
    ad2.name = BEND_NODE + "_" + it.uid
    ad2.label = "Mouth: corners"
    ad2.location = (x + 180, y + 220)
    nt.links.new(add.outputs[0], ad2.inputs[0])
    nt.links.new(cb.outputs[0], ad2.inputs[1])
    return ad2.outputs[0], g.outputs["Ofs"]


BEND_NODE = "FSKR_MouthBend"
BEND_W = 0.2        # 이만큼(칸 폭 대비) 옆에서
BEND_A = 0.2        # 이만큼(칸 높이 대비) 오르내림 (입꼬리 = 1 일 때)


def mats_need_bend(s):
    """입꼬리 노드가 아직 없는 얼굴 머티리얼이 있는 캔버스 (다시 만들 대상)."""
    from . import eye as EY
    out = []
    for it in s.atlases:
        if not (AT.is_morph(it) and it.mver >= 1 and len(it.msets)):
            continue
        ng = bpy.data.node_groups.get(group_name(it))
        if ng is None:
            continue
        for m in bpy.data.materials:
            nt = m.node_tree
            if nt is None:
                continue
            uses = any(n.type == 'GROUP' and n.node_tree == ng
                       for n in nt.nodes)
            old9 = (BEND_NODE + "_" + it.uid) not in nt.nodes
            for st, _L in EY.mouth_layers(s, it):
                ob9 = bpy.data.objects.get(st.target) if st.target else None
                nolive = ob9 is not None and ob9.get("fskr_lm_ver", 0) < 1
                if uses and (old9 or nolive) and \
                        st.uid not in [x.uid for x in out]:
                    out.append(st)
    return out


# ------------------------------------------------------------------
# 설정 변경
# ------------------------------------------------------------------

_BUSY = [False]


def on_change(self, context):
    if _BUSY[0]:
        return
    it = AT._owner_atlas(self) if not hasattr(self, "msets") else self
    if it is None:
        return
    _BUSY[0] = True
    try:
        s = (context or bpy.context).scene.fskr
        if hasattr(self, "box") and _ok(it, self.cell):
            rc = "%d,%d,%s" % (self.cell[0], self.cell[1], it.image)
            if str(self.get("mc", "")) != rc:             # 칸이 바뀔 때만 잼
                b = measure_cell(it, self.cell[0], self.cell[1])
                if b is not None:
                    self.box = b
                self["mc"] = rc
        refresh(s, it)
    finally:
        _BUSY[0] = False
    _redraw_ui(context)


def live_name(it, k):
    return "fskr_ml_%s_%s" % (it.uid, k)


def _live_obs(it):
    ob = bpy.data.objects.get(it.target) if it.target else None
    out = [ob] if ob is not None else []
    po = bpy.data.objects.get("FSKR_MouthPlate_" + it.uid)   # 떼어 낸 입 판
    if po is not None:
        out.append(po)
    return out


def live_set(rig, it, vals):
    """끄는 중인 값({입 키: 값})을 셰이더에 바로 넣음. 리그도 노드도 안 건드리고
    캔버스 오브젝트의 속성 숫자만 바꾼다."""
    ng = bpy.data.node_groups.get(group_name(it))
    if ng is None:
        return False
    if "Live" not in ng.nodes or ("L_" + OPEN) not in ng.nodes or \
            ng.nodes["Live"].bl_idname != "ShaderNodeAttribute":
        # 예전 버전에서 만든 노드: 한 번만 새로 만듦
        try:
            ng = group_build(bpy.context.scene.fskr, it)
        except Exception as e:
            print("FSKR mouth live upgrade:", e)
            return False
        if "Live" not in ng.nodes or \
                ng.nodes["Live"].bl_idname != "ShaderNodeAttribute":
            return False
    obs = _live_obs(it)
    if not obs:
        return False
    for ob in obs:
        ch = False
        for k in keys(it)[1:] + [OPEN, BEND]:
            if k in vals:
                v = float(vals[k])
            elif k == BEND:
                try:
                    v = max(-1.0, min(1.0, float(PV(rig)[prop_bend(it)])))
                except Exception:
                    v = 0.0
            else:
                try:
                    v = max(0.0, min(1.0, float(PV(rig)[prop(it, k)])))
                except Exception:
                    v = 1.0 if k == OPEN else 0.0
            n = live_name(it, k)
            if abs(float(ob.get(n, -1.0)) - v) > 1e-6:
                ob[n] = v
                ch = True
        n = live_name(it, "on")
        if float(ob.get(n, 0.0)) < 0.5:
            ob[n] = 1.0
            ch = True
        if ch:
            ob.update_tag()
    return True


def live_off(it):
    for ob in _live_obs(it):
        n = live_name(it, "on")
        if float(ob.get(n, 0.0)) > 0.5:
            ob[n] = 0.0
            ob.update_tag()


def upgrade_all(s):
    """예전 버전에서 만든 입 노드 그룹을 지금 구조로 다시 만든다 (애드온을 새로
    깔았거나 파일을 열었을 때 한 번). 다시 만든 개수."""
    n = 0
    if s is None or s.rig is None:
        return 0
    for it in s.atlases:
        try:
            if not AT.is_morph(it):
                continue
            ng = bpy.data.node_groups.get(group_name(it))
            if ng is None:
                continue
            if ng.get("fskr_sig", "") != _sig(s, it) or \
                    ("W_" + OPEN) not in ng.nodes or \
                    "Rest" not in ng.nodes or "LT_tkbx" not in ng.nodes \
                    or "RestOn" not in ng.nodes \
                    or ("L_" + BEND) not in ng.nodes:
                ensure_props(s.rig, it)
                refresh(s, it)
                n += 1
        except Exception as e:
            print("FSKR mouth upgrade:", it.name, e)
    return n


def refresh(s, it):
    """노드 그룹 값을 다시 쓰고 화면을 갱신."""
    if s.rig is None:
        return
    ng0 = bpy.data.node_groups.get(group_name(it))
    n0 = len(ng0.nodes) if ng0 is not None else -1
    p0 = ng0.nodes[0].as_pointer() if n0 > 0 else 0
    ng1 = group_build(s, it)
    if (ng1 is ng0 and n0 > 0 and len(ng1.nodes) == n0
            and ng1.nodes[0].as_pointer() == p0):
        return      # 숫자만 바뀜: 노드가 알아서 갱신됨 (리그까지 다시 계산 안 함)
    try:
        VT(s.rig)
        ob = bpy.data.objects.get(it.target)
        if ob is not None:
            ob.update_tag()
    except Exception:
        _quiet()


# ------------------------------------------------------------------
# 표정 프리셋에 담기
# ------------------------------------------------------------------

def state_capture(d, rig, it):
    d["ms"] = set_now(rig, it)
    d["mx"] = ex_now(rig, it)
    try:
        d["mb"] = round(float(PV(rig).get(prop_bend(it), 0.0)), 4)
    except Exception:
        _quiet()


def state_apply(rig, it, d, key=False, frame=None):
    """프리셋/폴더 상태 → 입 세트. 예전 프리셋(입 칸만 있음)은 칸으로 세트를 찾음."""
    if not len(it.msets):
        return
    if "ms" in d:
        v = int(d["ms"])
    elif "mr" in d:
        v = set_for_cell(it, d["mr"], d.get("mc", 0))
    else:
        return
    p = prop_set(it)
    ensure_props(rig, it)
    PV(rig)[p] = max(0, min(len(it.msets) - 1, v))
    if key:
        AT._key(rig, p, frame)
    if "mb" in d:                # 입꼬리
        pb9 = prop_bend(it)
        PV(rig)[pb9] = float(d["mb"])
        if key:
            key_lin(rig, pb9, frame)
    if "mx" in d:                # 추가 입 (예전 프리셋에는 없음 → 그대로 둠)
        px = prop_ex(it)
        PV(rig)[px] = int(d["mx"]) if int(d["mx"]) in ex_allowed(it) else -1
        if key:
            AT._key(rig, px, frame)


# ------------------------------------------------------------------
# 예전 시퀀스 방식 → 새 방식
# ------------------------------------------------------------------

def _preset_cells(s, it):
    """표정 프리셋·폴더가 기억하는 이 입의 기준 칸들."""
    from . import eye as EY
    out = []
    for st in s.eyes:
        lids = {L.lid for L in st.layers if EY._layer_atlas(s, L) == it}
        if not lids:
            continue
        for pr in st.presets:
            try:
                data = json.loads(pr.data or "{}")
            except Exception:
                continue
            for lid, d in (data.get("layers") or {}).items():
                if lid in lids and isinstance(d, dict) and "mr" in d:
                    rc = (int(d["mr"]), int(d.get("mc", 0)))
                    if _ok(it, rc) and rc not in out:
                        out.append(rc)
    return out


def migrate_item(s, it):
    """시퀀스(닫힘·반·열림)를 입 세트로 옮긴다. 옮겼으면 True."""
    if not AT.is_morph(it) or it.mver >= 1:
        return False
    rig = s.rig
    base = None
    if rig is not None:
        try:
            base = (AT._get_val(rig, AT._prop_row(AT._row_source(s, it))),
                    AT._get_val(rig, AT._prop_col(it)))
        except Exception:
            base = None
    had = len(it.flaps) > 0
    if not len(it.msets):
        flaps = list(it.flaps)
        main = next((e for e in flaps if e.any_src), flaps[0] if flaps
                    else None)
        ms0 = it.msets.add()
        ms0.name = _tr("기본")
        sync_slots(it)

        def put(ms, k, cell):
            if cell is not None and _ok(it, cell):
                slot(ms, k)["cell"] = (int(cell[0]), int(cell[1]))

        def xf(ms, k, e, step):
            sl = slot(ms, k)
            try:
                sl["sx"] = float(getattr(e, step + "_sx"))
                sl["sy"] = float(getattr(e, step + "_sy"))
                sl["px"] = float(getattr(e, step + "_px"))
                sl["py"] = float(getattr(e, step + "_py"))
            except Exception:
                _quiet()

        if main is not None:
            res = AT._flap_resolve(main, it)
            cl = res[0][0] or (base if base and _ok(it, base) else None)
            put(ms0, "N", cl)
            put(ms0, "A", res[2][0])
            if not main.single:
                xf(ms0, "N", main, "closed")
                xf(ms0, "A", main, "open")
        elif base is not None:
            put(ms0, "N", base)
        seen = {tuple(slot(ms0, "N").cell)}
        for e in flaps:
            if e is main or e.any_src:
                continue
            src = AT._cell_ok(e.src, it)
            if src is None or src in seen:
                continue
            seen.add(src)
            ms = it.msets.add()
            ms.name = e.name or ("%d-%d" % src)
            sync_slots(it)
            res = AT._flap_resolve(e, it)
            put(ms, "N", src)
            if e.single:               # 말해도 그 입 그대로
                for k in VOWELS:
                    put(ms, k, src)
            else:
                put(ms, "A", res[2][0] or src)
                xf(ms, "A", e, "open")
        for rc in _preset_cells(s, it):
            if rc in seen:
                continue
            seen.add(rc)
            ms = it.msets.add()
            ms.name = "%d-%d" % rc
            sync_slots(it)
            put(ms, "N", rc)
    sync_slots(it)
    measure(it)
    it.mver = 1
    try:      # 예전 입 뷰포트 컨트롤러(시퀀스 목록 + 말하기 슬라이더)는 치움
        from . import atlas_vp as VP
        if rig is not None and VP.vp_exists(rig, it):
            VP.vp_remove(bpy.context, rig, it)
    except Exception as e:
        print("FSKR mouth vp:", e)
    if rig is not None:
        ensure_props(rig, it)
        if base is not None:
            PV(rig)[prop_set(it)] = set_for_cell(it, base[0], base[1])
    return had


def migrate(s):
    """모든 캔버스 입을 새 방식으로. 예전 시퀀스에서 옮긴 개수를 돌려준다."""
    n = 0
    todo = [it for it in s.atlases if AT.is_morph(it) and it.mver < 1]
    for it in todo:
        try:
            if migrate_item(s, it):
                n += 1
        except Exception as e:
            print("FSKR mouth migrate:", it.name, e)
    if todo and s.rig is not None:
        from . import eye as EY
        for st in s.eyes:
            try:
                if any(EY._layer_atlas(s, L) in todo for L in st.layers):
                    EY.eye_build(s, st)
            except Exception as e:
                print("FSKR mouth migrate build:", e)
    return n


@bpy.app.handlers.persistent
def _on_load(*_a):
    def run():
        try:
            for sc in bpy.data.scenes:
                s = getattr(sc, "fskr", None)
                if s is not None and s.rig is not None:
                    migrate(s)
        except Exception as e:
            print("FSKR mouth load:", e)
        groups_fresh_all()
        mats_fresh_all()
        try:
            preload_all()
        except Exception as e:
            print("FSKR preload:", e)
        return None
    try:
        bpy.app.timers.register(run, first_interval=0.5)
    except Exception:
        _quiet()


# ------------------------------------------------------------------
# 립싱크
# ------------------------------------------------------------------

def _simplify(vals, eps=0.02):
    """직선으로 이어도 eps 안에 드는 점은 뺀다 → 남길 인덱스."""
    n = len(vals)
    if n <= 2:
        return list(range(n))
    keep = [0]
    a = 0
    for i in range(2, n):
        ok = True
        for j in range(a + 1, i):
            t = (j - a) / float(i - a)
            if abs(vals[a] + (vals[i] - vals[a]) * t - vals[j]) > eps:
                ok = False
                break
        if not ok:
            keep.append(i - 1)
            a = i - 1
    keep.append(n - 1)
    return keep


def lip_item(s):
    """립싱크를 굽는 모음 슬라이더 방식의 입 (없으면 None)."""
    for it in s.atlases:
        try:
            if it.lip_on and AT.is_morph(it):
                return it
        except Exception:
            continue
    return None


def lip_pad(s):
    """립싱크 편집기의 패드용: (입, {모음 키('_A' …): 패드 위치(-1~1)},
    [[둘레 각도, 모음 키], …]). 위치는 뷰포트 입 패드와 같다
    (위쪽 반만: 왼쪽 아래 → 왼쪽 위 → 위 → 오른쪽 위 → 오른쪽 아래)."""
    it = lip_item(s)
    if it is None:
        return None, {}, []
    pm = pad_map(it)
    vm, ring = {}, []
    for ang, sl in _pad_ring(pm):
        k = pm[sl]
        if k not in VOWELS:
            continue
        x, y = _pad_sq(ang)
        vm["_" + k] = (float(x), max(0.0, float(y)))
        ring.append([float(ang), "_" + k])
    return it, vm, ring


def lip_pad_weights(it, x, y):
    """편집기 패드 위치 → {모음: 값} (뷰포트 패드와 같은 계산)."""
    ws = pad_weights(pad_map(it), float(x), float(y))
    return {k: max(0.0, min(1.0, float(w))) for k, w in ws.items()
            if k in VOWELS}


def _lip_bend_fc(s):
    it = lip_item(s)
    rig = s.rig
    if it is None or rig is None:
        return None, None, None
    p = prop_bend(it)
    fcs = AT._fcurves_for(rig, '["%s"]' % p)
    return it, p, (fcs[0] if fcs else None)


def lip_bend_now(s):
    """지금 프레임의 입꼬리 값 (-1 ~ +1). 립싱크용 입이 없으면 None."""
    it = lip_item(s)
    if it is None or s.rig is None:
        return None
    try:
        return max(-1.0, min(1.0, float(PV(s.rig).get(prop_bend(it), 0.0))))
    except Exception:
        return 0.0


def lip_bend_keys(s):
    """입꼬리 키 [[프레임, 값], …] (편집기에 표시)."""
    _it, _p, fc = _lip_bend_fc(s)
    if fc is None:
        return []
    return [[round(float(k.co[0]), 2), round(float(k.co[1]), 4)]
            for k in fc.keyframe_points]


def lip_bend_set(s, v, frame=None, key=False):
    """입꼬리 값을 적고 (key 면 그 프레임에 키), 끄는 동안의 미리 보기를 끔."""
    it = lip_item(s)
    rig = s.rig
    if it is None or rig is None:
        return False
    p = prop_bend(it)
    PV(rig)[p] = max(-1.0, min(1.0, float(v)))
    if key:
        key_lin(rig, p, frame)
    live_off(it)
    VT(rig)
    return True


def lip_bend_del(s, frame):
    """그 프레임의 입꼬리 키를 지움. 지운 개수."""
    _it, _p, fc = _lip_bend_fc(s)
    if fc is None:
        return 0
    n = 0
    pts = fc.keyframe_points
    for i in range(len(pts) - 1, -1, -1):
        if abs(pts[i].co[0] - float(frame)) < 0.5:
            pts.remove(pts[i], fast=True)
            n += 1
    if n:
        fc.update()
        try:
            VT(s.rig)
        except Exception:
            _quiet()
    return n


def lip_bend_restore(s, keys, v=None):
    """입꼬리 키를 통째로 바꿈 (편집기의 실행 취소 / 다시 실행)."""
    it, p, fc = _lip_bend_fc(s)
    rig = s.rig
    if it is None or rig is None:
        return False
    if fc is not None:
        pts = fc.keyframe_points
        for i in range(len(pts) - 1, -1, -1):
            pts.remove(pts[i], fast=True)
        fc.update()
    if v is not None and not keys:
        PV(rig)[p] = max(-1.0, min(1.0, float(v)))
    sc = bpy.context.scene
    for f, val in (keys or []):
        PV(rig)[p] = max(-1.0, min(1.0, float(val)))
        key_lin(rig, p, int(round(float(f))))
    if keys:
        _it, _p, fc = _lip_bend_fc(s)
        if fc is not None:
            try:
                PV(rig)[p] = float(fc.evaluate(sc.frame_current))
            except Exception:
                _quiet()
    live_off(it)
    VT(rig)
    return True


# 구간 안의 '가장 크게 벌어지는 시점' (편집기에서 구간 위의 손잡이로 정함)
#   그 시점에 가장 크게 (손잡이 높이), 그 앞은 PRE 배, 그 뒤는 POST 배로 유지.
#   올라가는 데 RISE 프레임, 내려오는 데 FALL 프레임 (S자 곡선).
PEAK_PRE, PEAK_POST, PEAK_RISE, PEAK_FALL = 0.6, 0.75, 3, 3


def peak_env(f, fs, fe, kt):
    """구간 [fs, fe] 의 프레임 f 에서의 벌림 배율 (가장 큰 곳 = 1)."""
    p = fs + int(round(max(0.0, min(1.0, kt)) * (fe - fs)))
    if f <= p:
        d = p - f
        if d >= PEAK_RISE:
            return PEAK_PRE
        u = 1.0 - d / float(PEAK_RISE)
        return PEAK_PRE + (1.0 - PEAK_PRE) * u * u * (3.0 - 2.0 * u)
    d = f - p
    if d >= PEAK_FALL:
        return PEAK_POST
    u = d / float(PEAK_FALL)
    return 1.0 + (PEAK_POST - 1.0) * u * u * (3.0 - 2.0 * u)


def _bez(f, x0, y0, x1, y1, x2, y2, x3, y3):
    """베지어 곡선(가로 = 프레임, 세로 = 값)에서 프레임 f 의 값."""
    if x3 - x0 < 1e-6:
        return y3
    a, b = 0.0, 1.0
    for _i in range(24):
        t = (a + b) * 0.5
        u = 1.0 - t
        x = u * u * u * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 \
            + t * t * t * x3
        if x < f:
            a = t
        else:
            b = t
    t = (a + b) * 0.5
    u = 1.0 - t
    return u * u * u * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 \
        + t * t * t * y3


def peak_bez(f, fs, fe, kt, kh):
    """손잡이 양쪽의 베지어 핸들로 다듬은 벌림 배율 (가장 큰 곳 = 1).
    kh = (왼쪽 길이 0~1, 왼쪽 높이, 오른쪽 길이 0~1, 오른쪽 높이); 높이는
    가장 큰 값에 대한 차이 (0 = 수평). 999 = 기본 (길이 0.5, 높이 0).
    핸들을 구간 끝의 기본 높이(앞 0.6배 · 뒤 0.75배)보다 아래로 내리면 구간
    끝도 그 높이까지 따라 내려간다 (핸들을 내리면 끝까지 내려가게)."""
    def g(i, d):
        v = float(kh[i]) if i < len(kh) else 999.0
        return d if v > 900.0 else v
    lx, ly = max(0.0, min(1.0, g(0, 0.5))), max(-1.0, min(0.5, g(1, 0.0)))
    rx, ry = max(0.0, min(1.0, g(2, 0.5))), max(-1.0, min(0.5, g(3, 0.0)))
    p = fs + int(round(max(0.0, min(1.0, kt)) * (fe - fs)))
    if f == p:
        return 1.0
    if f < p:
        sp = float(p - fs)
        e0 = max(0.0, min(PEAK_PRE, 1.0 + ly))
        return max(0.0, _bez(f, fs, e0, fs + sp / 3.0, e0,
                             p - lx * sp, 1.0 + ly, p, 1.0))
    sp = float(fe - p)
    e1 = max(0.0, min(PEAK_POST, 1.0 + ry))
    return max(0.0, _bez(f, p, 1.0, p + rx * sp, 1.0 + ry,
                         fe - sp / 3.0, e1, fe, e1))


def seg_env(f, sg, kt):
    """구간 sg 의 프레임 f 에서의 벌림 배율: 베지어 핸들을 잡았으면 그 곡선."""
    kh = tuple(getattr(sg, "kh", ()) or ())
    if any(float(q) < 900.0 for q in kh):
        return peak_bez(f, int(sg.fs), int(sg.fe),
                        kt if kt < 900.0 else 0.5, kh)
    return peak_env(f, int(sg.fs), int(sg.fe), kt) if kt < 900.0 else 1.0


def lip_release(s):
    """말끝에서 입이 닫히는 데 걸리는 프레임 수 (편집기의 '닫힘', 0 이면 끔).

    기본 4프레임 (24fps 에서 약 0.17초: 사람이 말을 마치고 입을 다무는 데
    걸리는 시간과 비슷). 1.0.427 ~ 1.0.429 에서는 '블렌딩 + 2' 였다."""
    return max(0, min(12, int(getattr(s, "lipsync_ease_out", 4))))


def lip_attack(s):
    """말을 시작할 때 입이 열리는 데 걸리는 프레임 수 (편집기의 '열림')."""
    return max(0, min(12, int(getattr(s, "lipsync_ease_in", 2))))


def lip_bake(s, rig, it, start, n, opens, prev=None):
    """립싱크 구간(모음)과 음량으로 모음 슬라이더 키를 굽는다."""
    ensure_props(rig, it)
    full = max(0.05, float(it.lip_th_open))
    arr = {k: [0.0] * n for k in VOWELS}
    shut = set()     # 입 다묾 구간의 프레임: 다듬은 뒤에도 꼭 닫음
    pin = set()      # 손으로 정한 입 모양의 프레임: 다듬은 뒤에도 그 값 그대로
    lo = float(getattr(it, "mthr", 0.15)) + 0.03    # 구간 안에서는 닫히지 않게
    for sg in s.lipsync_segs:
        kt9 = float(getattr(sg, "kt", 999.0))
        ka9 = float(getattr(sg, "ka", 999.0))
        peak = kt9 < 900.0 or ka9 < 900.0 or any(
            float(q) < 900.0 for q in (getattr(sg, "kh", ()) or ()))
        if float(sg.px) < 900.0 and float(sg.py) < 900.0:
            # 편집기 패드에서 손으로 정한 입 모양: 그 위치의 값을 그대로
            ws = lip_pad_weights(it, sg.px, sg.py)
            if max(list(ws.values()) or [0.0]) < 0.02:
                # 닫힘 자리(패드 아래 가운데)에 둔 구간: 꼭 닫음
                for f in range(max(0, int(sg.fs) - start),
                               min(n - 1, int(sg.fe) - start) + 1):
                    shut.add(f)
                continue
            top = max(list(ws.values()) or [1.0])
            for f in range(max(0, int(sg.fs) - start),
                           min(n - 1, int(sg.fe) - start) + 1):
                pin.add(f)
                g9 = 1.0
                if peak:    # 손잡이: 그 시점에 가장 크게 (높이 = 벌림 정도)
                    g9 = (ka9 if ka9 < 900.0 else 1.0) * seg_env(
                        f + start, sg, kt9)
                    g9 = max(g9, lo / max(top, 1e-6))
                for k9, w9 in ws.items():
                    if w9 * g9 > arr[k9][f]:
                        arr[k9][f] = w9 * g9
            continue
        k = str(sg.vowel)[-1:]
        if k not in arr:                   # '_N' = 입 다묾
            for f in range(max(0, int(sg.fs) - start),
                           min(n - 1, int(sg.fe) - start) + 1):
                shut.add(f)
            continue
        a9, b9 = max(0, int(sg.fs) - start), min(n - 1, int(sg.fe) - start)
        if peak:
            # 손잡이를 둔 구간: 소리 크기 대신 손잡이가 정한 모양으로
            # (높이를 안 정했으면 그 구간에서 소리가 가장 클 때의 값)
            amp = ka9 if ka9 < 900.0 else max(
                [max(0.35, min(1.0, (float(opens[f]) if f < len(opens)
                                     else full) / full))
                 for f in range(a9, b9 + 1)] or [1.0])
            for f in range(a9, b9 + 1):
                pin.add(f)
                e9 = seg_env(f + start, sg, kt9)
                arr[k][f] = min(1.0, max(lo, amp * e9))
            continue
        for f in range(a9, b9 + 1):
            o = float(opens[f]) if f < len(opens) else full
            arr[k][f] = max(0.35, min(1.0, o / full))
    done = False
    # 말이 끝나는 자리 (구간 뒤가 비어 있는 곳): '블렌딩' 프레임에 걸쳐 스르륵 닫음.
    # 그냥 두면 마지막 구간이 끝나는 순간 한 프레임 만에 뚝 닫힌다.
    cover = set()
    for sg in s.lipsync_segs:
        for f in range(max(0, int(sg.fs) - start),
                       min(n - 1, int(sg.fe) - start) + 1):
            cover.add(f)
    # 베지어 핸들을 구간 밖으로 뺀 길이 (ko = 왼쪽, 오른쪽 프레임 수; 0 = 안 뺌):
    # 그 가장자리의 블렌딩 · 열림 · 닫힘 길이를 이 값으로 바꾼다.
    over_l, over_r = {}, {}
    for sg in s.lipsync_segs:
        ko9 = tuple(getattr(sg, "ko", ()) or ())
        if len(ko9) >= 2:
            if int(ko9[0]) > 0:
                over_l[int(sg.fs) - start] = min(24, int(ko9[0]))
            if int(ko9[1]) > 0:
                over_r[int(sg.fe) - start] = min(24, int(ko9[1]))
    rel = lip_release(s)
    tails = []       # (마지막 프레임, [뒤따르는 빈 프레임 …], 길이)
    for f in sorted(cover):
        if f in shut or f + 1 >= n or (f + 1) in cover:
            continue
        r9 = over_r.get(f, 0) or rel
        run = []
        for t9 in range(1, r9 + 1):
            g = f + t9
            if g >= n or g in cover:
                break
            run.append(g)
        if run:
            tails.append((f, run, r9))
    att = lip_attack(s)
    heads = []       # (첫 프레임, [그 앞의 빈 프레임 …, 가까운 것부터], 길이)
    for f in sorted(cover):
        if f in shut or f - 1 < 0 or (f - 1) in cover:
            continue
        r9 = over_l.get(f, 0) or att
        run = []
        for t9 in range(1, r9 + 1):
            g = f - t9
            if g < 1 or g in cover:     # (범위의 첫 프레임은 0 으로 둔다:
                break                   #  그 앞은 첫 키 값이 그대로 이어짐)
            run.append(g)
        if run:
            heads.append((f, run, r9))
    # 추가 입 벌림: 어느 모음이든 가장 큰 값 (추가 입도 같이 뻐끔거리게)
    arr[OPEN] = [max(arr[k][i] for k in VOWELS) for i in range(n)]
    open_ensure(rig, it)
    SM = {}
    for k in list(VOWELS) + [OPEN]:
        v = arr[k]
        # 구간 경계를 한 프레임씩 풀어 줌 (툭 끊기지 않게)
        sm = [0.0] * n
        for i in range(n):
            a = v[i - 1] if i > 0 else v[i]
            b = v[i + 1] if i < n - 1 else v[i]
            sm[i] = 0.25 * a + 0.5 * v[i] + 0.25 * b
        for i in pin:         # 패드에서 잡은 자리 그대로 (구간 끝 · 한 프레임
            sm[i] = v[i]      # 짜리 구간에서도 옆 모음에 끌려가지 않게)
        for i in shut:        # 입술소리 등: 양옆 값이 번져 들어오지 않게
            sm[i] = 0.0
        SM[k] = sm
    # 구간과 구간이 맞닿은 곳: '블렌딩' 프레임에 걸쳐 앞 모양에서 뒤 모양으로
    # 넘어간다 (경계 양쪽으로 절반씩, S자 곡선). 구간 길이의 절반을 넘지는 않아서
    # 구간 가운데는 정한 값 그대로다. 블렌딩 0 = 바로 바뀜.
    hb = (max(0, min(12, int(getattr(s, "lipsync_blend", 2)))) + 1) // 2
    vs = []
    for sg in s.lipsync_segs:
        a9 = max(0, int(sg.fs) - start)
        b9 = min(n - 1, int(sg.fe) - start)
        if b9 < a9 or a9 in shut:
            continue
        vs.append((a9, b9))
    vs.sort()
    for (a0, b0), (a1, b1) in zip(vs[:-1], vs[1:]):
        if a1 != b0 + 1:
            continue
        la, lb = b0 - a0 + 1, b1 - a1 + 1
        h = min(hb, la // 2, lb // 2)
        # 핸들을 옆 구간 안으로 뺐으면 그쪽은 그 길이만큼 (옆 구간의 반대쪽
        # 블렌딩 자리는 남겨 둠), 아니면 기본 길이
        hl = min(over_l[a1], la - min(hb, la // 2)) if a1 in over_l else h
        hr = min(over_r[b0], lb - min(hb, lb // 2)) if b0 in over_r else h
        if hl < 1 and hr < 1:
            continue
        for k in SM:
            va, vb = arr[k][b0], arr[k][a1]
            for f, x in [(b0 - d, -(d + 0.5)) for d in range(hl)] + \
                    [(a1 + d, d + 0.5) for d in range(hr)]:
                u = (x + hl) / float(hl + hr)
                w = u * u * (3.0 - 2.0 * u)
                own = arr[k][f]
                SM[k][f] = (own * (1.0 - w) + vb * w) if x < 0 else \
                    (va * (1.0 - w) + own * w)
    # 말끝: 마지막 값에서 '입 열림 시작' 까지 S자 곡선으로 줄인 뒤 닫는다.
    # 입 그림은 가장 큰 모음 값이 '입 열림 시작' 을 넘는 동안에만 그 모음 그림이고
    # (값에 따라 크기가 줄어듦), 그 아래로 내려가면 바로 닫힌 입 그림으로 바뀐다.
    # 그래서 0 까지 줄이면 화면에서는 첫 프레임에 뚝 닫힌 것처럼 보인다:
    # 보이는 범위 (마지막 값 → 입 열림 시작) 안에서 줄여야 스르륵 닫힌다.
    thr = float(getattr(it, "mthr", 0.15)) + 0.01
    # 말의 시작도 같은 식으로: 첫 값에 이르기까지 그 앞의 빈 프레임에서 열린다
    # (소리보다 살짝 먼저 열리기 시작하는 쪽이 자연스럽다).
    base = {k: list(SM[k]) for k in SM}      # 서로의 결과를 다시 늘이지 않게
    for ends in (tails, heads):
        for f, run, span in ends:
            best = max(base[k][f] for k in VOWELS)
            if best <= thr:
                continue          # 이미 닫힌 그림이 나오는 크기
            for j, g in enumerate(run):
                w = 0.5 * (1.0 + math.cos(math.pi * (j + 1) / (span + 1.0)))
                fac = (thr + (best - thr) * w) / best
                for k in SM:
                    if base[k][f] * fac > SM[k][g]:
                        SM[k][g] = base[k][f] * fac
    for k in list(VOWELS) + [OPEN]:
        sm = SM[k]
        path = '["%s"]' % prop(it, k)
        try:
            kfi(PV(rig), data_path=path, frame=start, group="Sprite Sheet")
        except Exception:
            continue
        fcs = AT._fcurves_for(rig, path)
        if not fcs:
            continue
        rngs = [(start, start + n)]
        if prev and len(prev) == 2:
            rngs.append((int(prev[0]), int(prev[0]) + int(prev[1])))
        for fc in fcs:
            pts = fc.keyframe_points
            for i in range(len(pts) - 1, -1, -1):
                f = pts[i].co[0]
                if any(a - 0.5 <= f <= b + 0.5 for a, b in rngs):
                    pts.remove(pts[i], fast=True)
            fc.update()
        fc = fcs[0]
        keep = _simplify(sm)
        pts = fc.keyframe_points
        base = len(pts)
        pts.add(len(keep) + 1)
        for j, i in enumerate(keep):
            p = pts[base + j]
            p.co = (float(start + i), sm[i])
            p.interpolation = 'LINEAR'
        p = pts[base + len(keep)]
        p.co = (float(start + n), 0.0)
        p.interpolation = 'LINEAR'
        fc.update()
        done = True
    return done


# ------------------------------------------------------------------
# 오퍼레이터
# ------------------------------------------------------------------

def _item(context, uid):
    s = context.scene.fskr
    return s, AT._find(s, uid)


class FSKR_OT_mouth_setup(bpy.types.Operator):
    bl_idname = "fskr.mouth_setup"
    bl_label = "입 세트 만들기"
    bl_description = "닫힘·A·I·U·E·O 입 모양을 지정하는 세트를 만듭니다"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    uid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        s, it = _item(context, self.uid)
        if it is None:
            return {'CANCELLED'}
        it.mver = 0
        had = migrate(s)
        if had:
            self.report({'INFO'}, _tr("예전 시퀀스 방식을 새 입 슬라이더로 "
                                      "옮겼습니다. 립싱크는 다시 구워 주세요"))
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_mouth_set_add(bpy.types.Operator):
    bl_idname = "fskr.mouth_set_add"
    bl_label = "입 세트 추가"
    bl_description = ("입 그림 한 벌(닫힘·A·I·U·E·O)을 더 만듭니다. 표정 프리셋이 "
                      "어느 세트를 쓸지 기억합니다")
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    uid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        s, it = _item(context, self.uid)
        if it is None:
            return {'CANCELLED'}
        ms = it.msets.add()
        ms.name = _tr("입 세트 %d") % len(it.msets)
        sync_slots(it)
        refresh(s, it)
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_mouth_set_remove(bpy.types.Operator):
    bl_idname = "fskr.mouth_set_remove"
    bl_label = "입 세트 지우기"
    bl_description = "이 입 세트를 지웁니다"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    uid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    index: bpy.props.IntProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        s, it = _item(context, self.uid)
        if it is None or not (0 < self.index < len(it.msets)):
            return {'CANCELLED'}
        it.msets.remove(self.index)
        rig = s.rig
        if rig is not None:
            p = prop_set(it)
            if int(PV(rig).get(p, 0)) >= len(it.msets):
                PV(rig)[p] = 0
        refresh(s, it)
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_mouth_set_use(bpy.types.Operator):
    bl_idname = "fskr.mouth_set_use"
    bl_label = "이 세트 쓰기"
    bl_description = ("지금 이 입 세트를 씁니다 (키를 넣으면 프레임마다 바꿀 수 있고, "
                      "표정 프리셋에 저장됩니다)")
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    uid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    index: bpy.props.IntProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        s, it = _item(context, self.uid)
        rig = s.rig
        if it is None or rig is None:
            return {'CANCELLED'}
        ensure_props(rig, it)
        p = prop_set(it)
        PV(rig)[p] = max(0, min(len(it.msets) - 1, self.index))
        if AT._autokey_on(it):
            AT._key(rig, p)
        VT(rig)
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_mouth_bend0(bpy.types.Operator):
    bl_idname = "fskr.mouth_bend0"
    bl_label = "입꼬리 되돌리기"
    bl_description = "입꼬리를 0(원래 그림)으로 되돌립니다"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    uid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        s, it = _item(context, self.uid)
        if it is None or s.rig is None:
            return {'CANCELLED'}
        PV(s.rig)[prop_bend(it)] = 0.0
        if AT._autokey_on(it):
            key_lin(s.rig, prop_bend(it))
        VT(s.rig)
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_mouth_ex(bpy.types.Operator):
    bl_idname = "fskr.mouth_ex"
    bl_label = "추가 입 고르기"
    bl_description = ("시트의 이 칸을 추가 입으로 씁니다 (A·I·U·E·O보다 먼저 "
                      "보임). '없음'은 슬라이더대로 돌아갑니다")
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    uid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    idx: bpy.props.IntProperty(default=-1, options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        s, it = _item(context, self.uid)
        if it is None or s.rig is None:
            return {'CANCELLED'}
        ex_set(s.rig, it, self.idx)
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_mouth_extra_add(bpy.types.Operator):
    bl_idname = "fskr.mouth_extra_add"
    bl_label = "추가 입 (슬라이더)"
    bl_description = ("A·I·U·E·O 말고 다른 입 모양(3 입, 고양이 입 등)을 추가합니다. "
                      "슬라이더가 하나 더 생깁니다")
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    uid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        s, it = _item(context, self.uid)
        if it is None:
            return {'CANCELLED'}
        used = {e.key for e in it.mextras}
        i = 1
        while "X%d" % i in used:
            i += 1
        e = it.mextras.add()
        e.key = "X%d" % i
        e.name = "%s %d" % (_tr("추가 입"), i)
        sync_slots(it)
        refresh(s, it)
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_mouth_extra_remove(bpy.types.Operator):
    bl_idname = "fskr.mouth_extra_remove"
    bl_label = "추가 입 지우기"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    uid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    key: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        s, it = _item(context, self.uid)
        if it is None:
            return {'CANCELLED'}
        i = next((i for i, e in enumerate(it.mextras) if e.key == self.key),
                 -1)
        if i < 0:
            return {'CANCELLED'}
        it.mextras.remove(i)
        sync_slots(it)
        refresh(s, it)
        _redraw_ui(context)
        return {'FINISHED'}


# ------------------------------------------------------------------
# 뷰포트 입 패드 (2D, 위쪽 반만): 아랫변 가운데 = 닫힘, 5방향 = 입 모양
# ------------------------------------------------------------------

PAD_SLOTS = (("right", 0.0), ("ur", 45.0), ("up", 90.0), ("ul", 135.0),
             ("left", 180.0))
_PAD_ANG = dict(PAD_SLOTS)
_PAD_DEF = (("left", "I"), ("ul", "E"), ("up", "A"), ("ur", "O"),
            ("right", "U"))
_PAD_FREE = ()


def pad_map(it):
    """패드 칸 → 입 키. 저장값이 없으면 기본 배치 (I·E·A·O·U 위쪽 반원,
    추가 입은 아래쪽)."""
    ks = set(keys(it)[1:])
    try:
        raw = json.loads(it.get("mpad", "") or "null")
    except Exception:
        raw = None
    if isinstance(raw, dict):
        return {sl: k for sl, k in raw.items()
                if sl in _PAD_ANG and k in ks}
    pm = {sl: k for sl, k in _PAD_DEF if k in ks}
    ex = [k for k in keys(it)[1:] if k not in VOWELS]
    for sl, k in zip(_PAD_FREE, ex):
        pm[sl] = k
    return pm


def pad_set(it, slot, key):
    pm = pad_map(it)
    if key and key != '-':
        for sl in [sl for sl, k in pm.items() if k == key]:
            del pm[sl]          # 한 입은 한 칸에만
        pm[slot] = key
    else:
        pm.pop(slot, None)
    it["mpad"] = json.dumps(pm)


def _pad_ring(pm):
    return sorted(((_PAD_ANG[sl], sl) for sl in pm), key=lambda a: a[0])


def _pad_sq(deg):
    """둘레 위치(칸 하나 = 45) → 정사각형 테두리 위의 점."""
    q = (deg / 45.0) % 8.0
    if q <= 1.0:
        return 1.0, q
    if q <= 3.0:
        return 2.0 - q, 1.0
    if q <= 5.0:
        return -1.0, 4.0 - q
    if q <= 7.0:
        return q - 6.0, -1.0
    return 1.0, q - 8.0


def _pad_deg(u, v):
    """손잡이 방향 → 둘레 위치. 변의 한가운데가 두 칸의 정확히 절반."""
    m = max(abs(u), abs(v)) or 1.0
    x, y = u / m, v / m
    if x >= 1.0 - 1e-9:
        q = y
    elif y >= 1.0 - 1e-9:
        q = 2.0 - x
    elif x <= -1.0 + 1e-9:
        q = 4.0 - y
    else:
        q = 6.0 + x
    return (q * 45.0) % 360.0


def pad_snap(u, v, r, half=False):
    """앵커 스냅 (드라이버 방식 패드와 같은 규칙): 가운데·변 중앙·모서리
    9곳 중 반경 r(이동 범위 대비) 안의 가장 가까운 곳으로 고정."""
    if r <= 0.0:
        return u, v
    best, bd = None, r
    for ax in (-1.0, 0.0, 1.0):
        for ay in ((0.0, 1.0) if half else (-1.0, 0.0, 1.0)):
            d = ((u - ax) ** 2 + (v - ay) ** 2) ** 0.5
            if d < bd:
                bd, best = d, (ax, ay)
    return best if best is not None else (u, v)


def sld_snap(t, r):
    """슬라이더 앵커 스냅: 시작·중간·끝 (반경은 드라이버 방식처럼 범위의 절반 기준)."""
    if r <= 0.0:
        return t
    best, bd = t, r * 0.5
    for a in (0.0, 0.5, 1.0):
        d = abs(t - a)
        if d < bd:
            bd, best = d, a
    return best


def pad_weights(pm, u, v):
    """손잡이 위치(-1~1) → {입 키: 값}. 가운데서 멀수록 크게, 방향은
    가까운 두 칸 사이를 섞는다."""
    out = {k: 0.0 for k in pm.values()}
    v = max(0.0, v)                     # 패드는 위쪽 반만
    r = min(1.0, max(abs(u), abs(v)))
    ring = _pad_ring(pm)
    if r < 1e-5 or not ring:
        return out
    if len(ring) == 1:
        out[pm[ring[0][1]]] = r
        return out
    th = _pad_deg(u, v)
    ia = max([i for i, (a, _s) in enumerate(ring) if a <= th + 1e-9]
             or [len(ring) - 1])
    ib = (ia + 1) % len(ring)
    span = (ring[ib][0] - ring[ia][0]) % 360.0 or 360.0
    t = ((th - ring[ia][0]) % 360.0) / span
    out[pm[ring[ia][1]]] += r * (1.0 - t)
    out[pm[ring[ib][1]]] += r * t
    return {k: round(w, 4) for k, w in out.items()}


def pad_pos(pm, vals):
    """{입 키: 값} → 손잡이 위치(-1~1). 가장 큰 입과 그 이웃 칸으로 잡는다."""
    ring = _pad_ring(pm)
    if not ring:
        return 0.0, 0.0
    ws = [max(0.0, float(vals.get(pm[sl], 0.0))) for _a, sl in ring]
    i = max(range(len(ring)), key=lambda j: ws[j])
    a = ws[i]
    if a < 1e-5:
        return 0.0, 0.0
    n = len(ring)
    ip, inx = (i - 1) % n, (i + 1) % n
    b, j, sign = 0.0, i, 1.0
    if n > 1:
        if ws[inx] >= ws[ip] and inx != i:
            b, j, sign = ws[inx], inx, 1.0
        elif ip != i:
            b, j, sign = ws[ip], ip, -1.0
        if pm[ring[j][1]] == pm[ring[i][1]]:
            b = 0.0
    r = min(1.0, a + b)
    if b < 1e-5:
        th = ring[i][0]
    else:
        span = ((ring[j][0] - ring[i][0]) * sign) % 360.0 or 360.0
        th = ring[i][0] + sign * span * (b / (a + b))
    if th % 360.0 > 180.0 + 1e-6:       # 아래쪽으로는 안 감 (I·U가 같이 켜진 경우 등)
        th, r = ring[i][0], min(1.0, a)
    x, y = _pad_sq(th)
    return x * r, max(0.0, y * r)


_PAD_ITEMS = []


def _pad_key_items(self, context):
    global _PAD_ITEMS
    out = [('-', _tr("비움"), "")]
    try:
        _s, it = _item(context, self.uid)
        if it is not None:
            out += [(k, label(it, k), "") for k in keys(it)[1:]]
    except Exception:
        _quiet()
    _PAD_ITEMS = out
    return _PAD_ITEMS


class FSKR_OT_mouth_pad_slot(bpy.types.Operator):
    bl_idname = "fskr.mouth_pad_slot"
    bl_label = "패드 칸에 입 지정"
    bl_description = ("뷰포트 입 패드의 이 방향에 둘 입을 고릅니다. 패드에 없는 "
                      "입은 옆에 슬라이더로 나옵니다")
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    uid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    slot: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    key: bpy.props.EnumProperty(items=_pad_key_items)

    def execute(self, context):
        s, it = _item(context, self.uid)
        if it is None or self.slot not in _PAD_ANG:
            return {'CANCELLED'}
        pad_set(it, self.slot, self.key)
        try:
            from .atlas_vp import vp_exists, vp_schedule
            if s.rig is not None and vp_exists(s.rig, it):
                vp_schedule(it.uid)
        except Exception:
            _quiet()
        _redraw_ui(context)
        return {'FINISHED'}


def draw_pad_map(col, it):
    """⑥ 패드 배치: 위 3칸 + 좌우 (아래 가운데 = 닫힘)."""
    pm = pad_map(it)
    b = col.column(align=True)
    g = b.column(align=True)
    g.active = False
    g.scale_y = 0.8
    g.label(text=_tr("패드 배치 · 아래 가운데 = 닫힘, 끝으로 갈수록 크게"))
    for rowsl in (("ul", "up", "ur"), ("left", None, "right")):
        r = b.row(align=True)
        for sl in rowsl:
            if sl is None:
                c = r.row(align=True)
                c.enabled = False
                c.operator("fskr.mouth_pad_slot", text=_tr("닫힘"))
                continue
            k = pm.get(sl)
            op = r.operator_menu_enum("fskr.mouth_pad_slot", "key",
                                      text=label(it, k) if k else "·")
            op.uid, op.slot = it.uid, sl


def key_lin(rig, p, frame=None):
    """모음 슬라이더 키 (LINEAR: 입이 서서히 벌어지게)."""
    fr = bpy.context.scene.frame_current if frame is None else frame
    path = '["%s"]' % p
    try:
        kfi(PV(rig), data_path=path, frame=fr, group="Sprite Sheet")
        for fc in AT._fcurves_for(rig, path):
            for kp in fc.keyframe_points:
                if abs(kp.co[0] - fr) < 0.5:
                    kp.interpolation = 'LINEAR'
            fc.update()
    except Exception:
        _quiet()


class FSKR_OT_mouth_key(bpy.types.Operator):
    bl_idname = "fskr.mouth_key"
    bl_label = "입 키 넣기"
    bl_description = "지금 프레임에 입 슬라이더와 입 세트 키를 넣습니다"
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    uid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    zero: bpy.props.BoolProperty(default=False,
                                 options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, props):
        return _tr("입 슬라이더를 모두 0으로 내립니다") if props.zero else \
            _tr("지금 프레임에 입 슬라이더와 입 세트 키를 넣습니다")

    def execute(self, context):
        s, it = _item(context, self.uid)
        rig = s.rig
        if it is None or rig is None:
            return {'CANCELLED'}
        ensure_props(rig, it)
        if self.zero:
            for k in keys(it)[1:]:
                PV(rig)[prop(it, k)] = 0.0
            VT(rig)
            if not AT._autokey_on(it):
                _redraw_ui(context)
                return {'FINISHED'}
        fr = context.scene.frame_current
        for k in keys(it)[1:]:
            key_lin(rig, prop(it, k), fr)
        AT._key(rig, prop_set(it))
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_mouth_measure(bpy.types.Operator):
    bl_idname = "fskr.mouth_measure"
    bl_label = "크기 다시 재기"
    bl_description = ("칸마다 입 그림이 차지하는 크기를 다시 잽니다 "
                      "(시트 이미지를 고쳤을 때)")
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    uid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        s, it = _item(context, self.uid)
        if it is None:
            return {'CANCELLED'}
        _MEAS.clear()
        _ALPHA.clear()
        if not measure(it, force=True):
            self.report({'WARNING'}, _tr("시트 이미지를 읽을 수 없어 크기를 "
                                         "재지 못했습니다"))
        refresh(s, it)
        _redraw_ui(context)
        return {'FINISHED'}


def part_candidates(s):
    """입으로 바꿀 수 있는 일반 파츠: '입' 태그(입 켬)인데 아직 일반 파츠인 것."""
    from . import eye as EY
    out = []
    for st in s.eyes:
        for L in st.layers:
            if getattr(L, "kind", 'PART') != 'PART':
                continue
            g = EY.find_tag(st, L.tag)
            if g is not None and g.mouth:
                out.append((st, L))
    return out


def _bake_cell(rig, L, P, e, syb):
    try:
        PV(rig)[P["px"]] = float(PV(rig).get(P["px"], 0.0)) + float(e.lpx)
        PV(rig)[P["py"]] = float(PV(rig).get(P["py"], 0.0)) + float(e.lpy)
        PV(rig)[P["rot"]] = float(PV(rig).get(P["rot"], 0.0)) + float(e.lrot)
        PV(rig)[P["op"]] = float(PV(rig).get(P["op"], 1.0)) * float(e.lop)
        PV(rig)[P["sx"]] = float(PV(rig).get(P["sx"], 1.0)) * float(e.lkx)
        if abs(float(e.lkx) - float(e.lky)) > 1e-6:
            L.scale_lock = False
        PV(rig)[P["sy"]] = syb * float(e.lky)
        VT(rig)
    except Exception as ex:
        print("FSKR mouth bake:", ex)


def place_lost(s, it):
    """1.0.269로 바꾼 입: 칸 보정이 빠져 자리가 틀어진 경우 (st, L, 칸 항목)."""
    from . import eye as EY
    if it.get("mbake") or not len(it.msets):
        return None
    ml = EY.mouth_layers(s, it)
    if not ml:
        return None
    st, L = ml[0][0], ml[0][1]
    n = slot(it.msets[0], 'N')
    if n is None or n.cell[0] < 0:
        return None
    e = EY._px_entry(L, int(n.cell[0]), int(n.cell[1]))
    if e is None:
        return None
    if abs(e.lpx) + abs(e.lpy) + abs(e.lrot) + abs(e.lkx - 1) + \
            abs(e.lky - 1) + abs(e.lop - 1) < 1e-6:
        return None
    return st, L, e


class FSKR_OT_mouth_place_fix(bpy.types.Operator):
    bl_idname = "fskr.mouth_place_fix"
    bl_label = "입을 원래 자리로 되돌리기"
    bl_description = ("입으로 바꾸면서 틀어진 위치와 크기를, 바꾸기 전 "
                      "자리로 되돌립니다")
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    uid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        from . import eye as EY
        s = context.scene.fskr
        it = next((a for a in s.atlases if a.uid == self.uid), None)
        hit = place_lost(s, it) if it is not None else None
        if hit is None or s.rig is None:
            return {'CANCELLED'}
        st, L, e = hit
        ast, aL = EY._anim_source(s, st, L)
        P = dict(zip(EY.ANIM_KEYS, EY._anim_props(ast, aL)))
        _bake_cell(s.rig, L, P, e, EY._cx_syb(s.rig, L, P))
        it["mbake"] = 1
        _redraw_ui(context)
        return {'FINISHED'}


def _to_mouth(context, s, st, L):
    """일반 파츠 → 입 파츠 (지금 보이는 칸이 닫힌 입이 됨)."""
    from . import eye as EY
    from . import face_ui as FU
    rig = s.rig
    sh = next((x for x in st.sheets if x.uid == L.sheet), None)
    if sh is None:
        sh = next((x for x in st.sheets if x.image == L.image), None)
    if sh is None or rig is None:
        return None
    try:
        idx = int(EY.part_cell_now(rig, st, L))
    except Exception:
        idx = 0
    # 이 칸에만 걸려 있던 배치 보정(위치·크기·회전·불투명도)을 공통 값에
    # 합쳐 둠: 입은 칸별 보정을 안 쓰므로, 안 합치면 입이 다른 자리로 감
    e = None
    P = None
    try:
        x = EY.cell_table(s, st, L)
        if x is not None:
            e, P = x.entry(*x.cur), dict(x.P)
    except Exception as ex:
        print("FSKR mouth bake:", ex)
    syb = EY._cx_syb(rig, L, P) if P else 1.0
    it = FU._mouth_atlas_for(context, s, st, sh, idx)
    L["atlas"] = it.uid
    L["kind"] = 1
    if e is not None:
        _bake_cell(rig, L, P, e, syb)
    it["mbake"] = 1
    it.lip_on = True       # 오디오 립싱크를 바로 쓸 수 있게
    ensure_sets(it, base=(idx // max(1, int(it.cols)),
                          idx % max(1, int(it.cols))))
    measure(it)
    it.mver = 1
    AT._build(s, it)
    EY.eye_build(s, st)
    return it


class FSKR_OT_mouth_from_part(bpy.types.Operator):
    bl_idname = "fskr.mouth_from_part"
    bl_label = "이 파츠를 입으로 쓰기"
    bl_description = ("이미 올려 둔 입 그림 파츠를 입 슬라이더로 움직이는 입으로 "
                      "바꿉니다. 지금 보이는 그림이 닫힌 입이 되고, 위치와 "
                      "크기는 그대로입니다")
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    uid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    lid: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        from . import eye as EY
        s = context.scene.fskr
        st = EY._find(s, self.uid)
        L = EY._layer(st, self.lid) if st is not None else None
        if L is None or s.rig is None:
            return {'CANCELLED'}
        if _to_mouth(context, s, st, L) is None:
            self.report({'ERROR'}, _tr("이 파츠의 시트를 찾지 못했습니다"))
            return {'CANCELLED'}
        _redraw_ui(context)
        return {'FINISHED'}


class FSKR_OT_mouth_create(bpy.types.Operator):
    bl_idname = "fskr.mouth_create"
    bl_label = "입 만들기"
    bl_description = ("입 모양 시트로 입 파츠를 만듭니다. 시트를 안 골랐으면 "
                      "이미지 파일을 고르는 창이 뜹니다 (오른쪽에서 열·행 수 입력)")
    bl_options = {'REGISTER', 'UNDO'}

    sheet: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    filepath: bpy.props.StringProperty(subtype='FILE_PATH')
    filter_image: bpy.props.BoolProperty(default=True, options={'HIDDEN'})
    filter_folder: bpy.props.BoolProperty(default=True, options={'HIDDEN'})
    cols: bpy.props.IntProperty(name="열 (가로 칸 수)", default=4, min=1,
                                max=64)
    rows: bpy.props.IntProperty(name="행 (세로 칸 수)", default=4, min=1,
                                max=64)

    def invoke(self, context, event):
        if self.sheet:
            return self.execute(context)
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def draw(self, context):
        col = self.layout.column()
        col.prop(self, "cols")
        col.prop(self, "rows")

    def execute(self, context):
        from . import eye as EY
        from . import face_ui as FU
        s = context.scene.fskr
        st = FU._canvas(s)
        if st is None or s.rig is None:
            self.report({'ERROR'}, _tr("① 얼굴 캔버스를 먼저 만드세요"))
            return {'CANCELLED'}
        if not self.sheet:
            n0 = len(st.sheets)
            r = bpy.ops.fskr.sheet_add(filepath=self.filepath,
                                       cols=self.cols, rows=self.rows)
            if 'FINISHED' not in r or len(st.sheets) <= n0:
                return {'CANCELLED'}
            self.sheet = st.sheets[len(st.sheets) - 1].uid
        sh = next((x for x in st.sheets if x.uid == self.sheet), None)
        if sh is None:
            return {'CANCELLED'}
        g = next((t for t in st.tags if t.mouth), None)
        if g is None:
            g = FU.new_tag(st, _tr("입"))
            g.mouth = True
        n0 = len(st.layers)
        r = bpy.ops.fskr.part_add(sheet=sh.uid, mouth_tag=g.uid)
        if 'FINISHED' not in r or len(st.layers) <= n0:
            self.report({'ERROR'}, _tr("입 파츠를 만들지 못했습니다"))
            return {'CANCELLED'}
        L = st.layers[st.layer_index]
        it = EY._layer_atlas(s, L)
        if it is not None:
            rig = s.rig
            ensure_sets(it, base=(AT._get_val(rig, AT._prop_row(it)),
                                  AT._get_val(rig, AT._prop_col(it))))
            measure(it)
            it.mver = 1
            it.lip_on = True
            refresh(s, it)
        _redraw_ui(context)
        return {'FINISHED'}


# ------------------------------------------------------------------
# 패널
# ------------------------------------------------------------------

def draw_start(layout, context, s, first):
    """⑥ 맨 위: 입이 아직 없으면 만드는 방법, 있으면 한 줄 안내."""
    from . import face_ui as FU
    st = FU._canvas(s)
    cands = part_candidates(s)
    if not first and not cands:
        g = layout.column(align=True)
        g.scale_y = 0.85
        g.active = False
        g.label(text=_tr("닫힘·A·I·U·E·O 칸을 고르고 슬라이더로 움직입니다"),
                icon='INFO')
        return
    b = layout.box().column(align=True)
    if cands:
        b.label(text=_tr("올려 둔 입 그림 파츠가 있습니다"), icon='INFO')
        for cst, L in cands:
            r = b.row()
            r.scale_y = 1.4
            op = r.operator("fskr.mouth_from_part", icon='FORWARD',
                            text=_tr("'%s' 파츠를 입으로 쓰기") % L.name)
            op.uid, op.lid = cst.uid, L.lid
        g = b.column(align=True)
        g.active = False
        g.scale_y = 0.8
        g.label(text=_tr("지금 보이는 그림이 닫힌 입이 됩니다 · 위치와 크기는 "
                         "그대로"))
        return
    if st is None:
        b.label(text=_tr("① 얼굴 캔버스를 먼저 만드세요"), icon='INFO')
        return
    b.label(text=_tr("입 만들기"), icon='INFO')
    for sh in st.sheets:
        r = b.row()
        r.scale_y = 1.2
        r.operator("fskr.mouth_create", icon='IMAGE_DATA',
                   text=_tr("시트 '%s' 로 입 만들기") % sh.name).sheet = sh.uid
    r = b.row()
    r.scale_y = 1.2
    r.operator("fskr.mouth_create", icon='FILE_FOLDER',
               text=_tr("입 시트 이미지를 불러와서 만들기"))
    g = b.column(align=True)
    g.active = False
    g.scale_y = 0.8
    g.label(text=_tr("칸마다 입 모양이 하나씩 그려진 이미지 한 장이면 됩니다"))


def order_info(s, it):
    """입 파츠가 그려지는 순서: (스택, 입 레이어, 바로 앞 파츠, 바로 뒤 파츠)."""
    from . import eye as EY
    ml = EY.mouth_layers(s, it)
    if not ml:
        return None
    st, L = ml[0]
    idx = {x.lid: k for k, x in enumerate(st.layers)}
    P = EY.layer_parent(st, L)
    sibs = EY.layer_children(st, P) if P is not None else \
        [x for x in st.layers if EY.layer_parent(st, x) is None]
    sibs = sorted(sibs, key=lambda n: idx[n.lid])
    i = next(k for k, x in enumerate(sibs) if x.lid == L.lid)
    return (st, L, sibs[i - 1] if i > 0 else None,
            sibs[i + 1] if i + 1 < len(sibs) else None)


class FSKR_OT_mouth_order(bpy.types.Operator):
    bl_idname = "fskr.mouth_order"
    bl_label = "입 그리는 순서"
    bl_description = ("입을 다른 파츠보다 앞에 / 뒤에 그립니다 (한 번에 파츠 "
                      "하나씩 넘어감)")
    bl_options = {'REGISTER', 'UNDO'}

    uid: bpy.props.StringProperty(options={'HIDDEN'})
    direction: bpy.props.IntProperty(default=-1, options={'HIDDEN'})

    def execute(self, context):
        from . import eye as EY
        s = context.scene.fskr
        it = AT._find(s, self.uid)
        o = order_info(s, it) if it is not None else None
        if o is None:
            return {'CANCELLED'}
        st, L = o[0], o[1]
        if not EY.tree_move(st, L, self.direction):
            return {'CANCELLED'}
        EY.eye_build(s, st)
        _redraw_ui(context)
        return {'FINISHED'}


def draw_order(col, s, it):
    """⑥ 입 그리는 순서 (파츠 목록에는 입이 없으므로 여기서 정함)."""
    o = order_info(s, it)
    if o is None:
        return
    st, L, front, back = o
    b = col.box().column(align=True)
    r = b.row(align=True)
    r.label(text=_tr("그리는 순서"), icon='RENDERLAYERS')
    sub = r.row(align=True)
    sub.enabled = front is not None
    op = sub.operator("fskr.mouth_order", text=_tr("앞으로"), icon='TRIA_UP')
    op.uid, op.direction = it.uid, -1
    sub = r.row(align=True)
    sub.enabled = back is not None
    op = sub.operator("fskr.mouth_order", text=_tr("뒤로"), icon='TRIA_DOWN')
    op.uid, op.direction = it.uid, 1
    g = b.column(align=True)
    g.active = False
    g.scale_y = 0.8
    g.label(text=_tr("바로 앞: %s") % (front.name if front is not None
                                     else _tr("없음 (맨 앞)")))
    g.label(text=_tr("바로 뒤: %s") % (back.name if back is not None
                                     else _tr("없음 (맨 뒤)")))


def draw_place(col, s, rig, it):
    """⑥ 입 위치·크기 (모든 입 모양 공통, 키 가능)."""
    from . import eye as EY
    ml = EY.mouth_layers(s, it)
    if not ml or rig is None:
        return
    st, L = ml[0][0], ml[0][1]
    ast, aL = EY._anim_source(s, st, L)
    P = EY._anim_props(ast, aL)
    if not all(p in PV(rig).keys() for p in P[:5]):
        return
    # ---- 추가 입 전용 (닫힘·A·I·U·E·O에는 안 먹음) ----
    b = col.box().column(align=True)
    hr = b.row(align=True)
    xi = ex_now(rig, it)
    rest_ed = rest_showing(rig, it)     # 상태 입이 나오는 중: 그 칸을 고침
    if rest_ed:
        xi = rest_now(rig, it)
    cols9 = max(1, int(it.cols))
    hr.label(text=(_tr("상태 입 위치·크기") if rest_ed
                   else _tr("추가 입 위치·크기"))
             + ((" · %d-%d" % (xi // cols9, xi % cols9)) if xi >= 0 else ""),
             icon='OBJECT_ORIGIN')
    if xi < 0:
        g = b.column(align=True)
        g.active = False
        g.label(text=_tr("추가 입을 하나 고르면 그 입의 크기를 맞출 수 있습니다"))
        b = b.column(align=True)
        b.enabled = False
    r = b.row(align=True)
    r.prop(it, "mex_px", text=_tr("좌우"))
    r.prop(it, "mex_py", text=_tr("상하"))
    # 크기는 입을 다 벌린 모양을 기준으로 정한다: '열림'이 끝까지가 아니면 잠금
    # (뷰포트의 크기 · 가로 · 세로 슬라이더와 같은 규칙)
    szlock = xi >= 0 and not rest_ed and open_now(rig, it) < 0.999
    r = b.row(align=True)
    r.enabled = not szlock
    r.prop(it, "mex_sx", text=_tr("크기") if it.mex_lock else _tr("가로"))
    if not it.mex_lock:
        r.prop(it, "mex_sy", text=_tr("세로"))
    r.prop(it, "mex_lock", text="",
           icon='LINKED' if it.mex_lock else 'UNLINKED')
    if rest_ed:
        b.label(text=_tr("상태 입이 편집됩니다"), icon='HIDE_OFF')
    if szlock:
        w9 = b.row()
        w9.alert = True
        w9.label(text=_tr("입 벌림 슬라이더가 '열림'에 가 있어야 합니다"),
                 icon='LOCKED')
    g = b.column(align=True)
    g.active = False
    g.scale_y = 0.8
    g.label(text=_tr("지금 고른 추가 입 하나에만 먹고, 입마다 따로 저장됩니다"))
    b.separator(factor=0.5)
    # 추가 입은 '열림' 슬라이더만큼 세로로 벌어진다 (언제나)
    r = b.row(align=True)
    r.prop(it, "mex_closed", text=_tr("다물었을 때 높이"), slider=True)
    r.prop(it, "mex_anchor", text="")
    # 상태 입: 벌림이 닫힘일 때 추가 입 대신 보여 줄 칸 (격자에서 Shift + 클릭)
    try:
        rp = rest_ensure(rig, it) if prop_rest(it) not in PV(rig).keys() \
            else prop_rest(it)
        ri = rest_now(rig, it)
        rr = b.row(align=True)
        rr.label(text=_tr("상태 입") + ": " + (
            "%d-%d" % (ri // cols9, ri % cols9) if ri >= 0 else _tr("없음")),
            icon='HIDE_OFF' if rest_showing(rig, it) else 'DOT')
        rr.prop(PV(rig), '["%s"]' % rp, text="")
        g9 = b.column(align=True)
        g9.active = False
        g9.scale_y = 0.8
        g9.label(text=_tr("격자에서 Shift + 클릭으로 정합니다. 닫힘일 때 "
                          "이 입이 대신 보입니다"))
    except Exception:
        _quiet()
    if xi >= 0 and float(it.mex_closed) >= 99.0:
        w9 = b.row()
        w9.alert = True
        w9.label(text=_tr("다물었을 때 높이가 100%면 열림/닫힘을 움직여도 "
                          "입이 그대로입니다"), icon='ERROR')
    # ---- 입 전체 (모든 입 공통): 접어 둠 ----
    b = col.box().column(align=True)
    if place_lost(s, it) is not None:
        fr = b.row()
        fr.alert = True
        fr.scale_y = 1.3
        fr.operator("fskr.mouth_place_fix", icon='LOOP_BACK').uid = it.uid
    hr = b.row(align=True)
    hr.prop(it, "mplace_open", text=_tr("입 전체 위치·크기 (모든 입 공통)"),
            icon='TRIA_DOWN' if it.mplace_open else 'TRIA_RIGHT',
            emboss=False)
    if not it.mplace_open:
        return
    op = hr.operator("fskr.eye_key", text="", icon='KEY_HLT')
    op.uid, op.lid, op.what = ast.uid, aL.lid, 'ANIM'
    r = b.row(align=True)
    r.prop(PV(rig), '["%s"]' % P[1], text=_tr("좌우"))
    r.prop(PV(rig), '["%s"]' % P[2], text=_tr("상하"))
    r = b.row(align=True)
    r.prop(PV(rig), '["%s"]' % P[3], text=_tr("크기") if L.scale_lock
           else _tr("가로"))
    if not L.scale_lock:
        r.prop(PV(rig), '["%s"]' % P[4], text=_tr("세로"))
    r.prop(L, "scale_lock", text="",
           icon='LINKED' if L.scale_lock else 'UNLINKED')
    op = b.operator("fskr.part_transform", icon='FULLSCREEN_ENTER',
                    text=_tr("뷰포트에서 잡아서 옮기기 (Ctrl+T)"))
    op.uid, op.lid = st.uid, L.lid


def draw(col, context, s, rig, it, has_icons):
    if not len(it.msets) or it.mver < 1:
        r = col.row()
        r.scale_y = 1.4
        r.operator("fskr.mouth_setup", icon='ADD').uid = it.uid
        return
    ks = keys(it)
    cur = set_now(rig, it)
    # ---- 슬라이더 ----
    sb = col.box().column(align=True)
    hr = sb.row(align=True)
    hr.label(text=_tr("입 슬라이더"), icon='SPEAKER')
    op = hr.operator("fskr.mouth_key", text="", icon='KEY_HLT')
    op.uid = it.uid
    op = hr.operator("fskr.mouth_key", text=_tr("입 다물기"), icon='LOOP_BACK')
    op.uid, op.zero = it.uid, True
    hr.prop(it, "autokey", text="", icon='REC')
    for k in ks[1:]:
        p = prop(it, k)
        if p in PV(rig).keys():
            sb.prop(PV(rig), '["%s"]' % p, text=label(it, k), slider=True)
    pbn = prop_bend(it)
    if pbn in PV(rig).keys():
        sb.separator(factor=0.5)
        br = sb.row(align=True)
        br.prop(PV(rig), '["%s"]' % pbn, text=_tr("입꼬리 (− 내림 · + 올림)"),
                slider=True)
        op = br.operator("fskr.mouth_bend0", text="", icon='LOOP_BACK')
        op.uid = it.uid
    g = sb.column(align=True)
    g.active = False
    g.scale_y = 0.8
    g.label(text=_tr("값이 가장 큰 입의 그림을, 슬라이더대로 섞은 크기로 "
                     "늘이거나 줄여서 보여 줍니다"))
    draw_place(col, s, rig, it)
    # ---- 세트 ----
    for si, ms in enumerate(it.msets):
        b = col.box().column(align=True)
        hr = b.row(align=True)
        hr.prop(ms, "expand", text="", emboss=False,
                icon='TRIA_DOWN' if ms.expand else 'TRIA_RIGHT')
        hr.prop(ms, "name", text="")
        op = hr.operator("fskr.mouth_set_use", text=_tr("이 세트 쓰기"),
                         depress=(si == cur),
                         icon='RADIOBUT_ON' if si == cur else 'RADIOBUT_OFF')
        op.uid, op.index = it.uid, si
        if si > 0:
            op = hr.operator("fskr.mouth_set_remove", text="", icon='X')
            op.uid, op.index = it.uid, si
        if not ms.expand:
            continue
        gf = b.grid_flow(row_major=True, columns=3, even_columns=True,
                         even_rows=False, align=True)
        for sl in ms.slots:
            c = gf.column(align=True)
            hr2 = c.row(align=True)
            hr2.label(text=label(it, sl.key))
            hr2.prop(sl, "show", text="", icon='PREFERENCES', emboss=False)
            if has_icons:
                c.template_icon_view(sl, "cell_pick", show_labels=True,
                                     scale=3.0, scale_popup=4.0)
            else:
                c.prop(sl, "cell_pick", text="")
            if not AT._cell_ok(sl.cell, it):
                w = c.row()
                w.active = False
                w.scale_y = 0.75
                w.label(text=_tr("기본 세트의 같은 모양을 씀")
                        if (si > 0 and sl.key != "N")
                        else _tr("아직 칸을 안 골랐습니다 (닫힌 입으로 대신함)"))
            if sl.show:
                t = c.column(align=True)
                r2 = t.row(align=True)
                r2.prop(sl, "sx")
                r2.prop(sl, "sy")
                r2 = t.row(align=True)
                r2.prop(sl, "px")
                r2.prop(sl, "py")
    r = col.row(align=True)
    r.operator("fskr.mouth_set_add", icon='ADD').uid = it.uid
    # ---- 추가 입: 시트에서 바로 고르는 입 (A·I·U·E·O보다 먼저 보임) ----
    xb = col.box().column(align=True)
    xr = xb.row(align=True)
    xr.label(text=_tr("추가 입 (시트에서 바로 고르기)"), icon='IMAGE_DATA')
    op = xr.operator("fskr.mouth_ex", text=_tr("없음"), icon='X',
                     depress=ex_now(rig, it) < 0)
    op.uid, op.idx = it.uid, -1
    if has_icons:
        xb.template_icon_view(it, "mex_pick", show_labels=True, scale=3.5,
                              scale_popup=4.0)
    else:
        xb.prop(it, "mex_pick", text="")
    g = xb.column(align=True)
    g.active = False
    g.scale_y = 0.8
    g.label(text=_tr("고르면 A·I·U·E·O 대신 이 입이 보입니다 · '없음'이면 "
                     "슬라이더대로"))
    if len(it.mextras):
        eb = col.box().column(align=True)
        for e in it.mextras:
            er = eb.row(align=True)
            er.prop(e, "name", text="")
            op = er.operator("fskr.mouth_extra_remove", text="", icon='X')
            op.uid, op.key = it.uid, e.key
    ob = col.column(align=True)
    ob.prop(it, "mthr", slider=True)
    ob.prop(it, "mflat", slider=True)
    ob.operator("fskr.mouth_measure", icon='FULLSCREEN_ENTER').uid = it.uid
    # ---- 립싱크 ----
    lb = col.box().column(align=True)
    lb.prop(it, "lip_on", text=_tr("립싱크: 모음 슬라이더로 굽기"),
            icon='SPEAKER')
    lr = lb.row(align=True)
    lr.active = it.lip_on
    lr.prop(it, "lip_th_open", text=_tr("이 음량이면 다 벌림"), slider=True)
    try:        # 입 따로 떼기 (옆얼굴 연출)
        _MP.draw(col, bpy.context.scene.fskr, it)
    except Exception as e:
        col.label(text=str(e), icon='ERROR')
    vb = col.box().column(align=True)
    vb.label(text=_tr("뷰포트 입 패드"), icon='ARMATURE_DATA')
    from .atlas_vp import vp_draw
    vp_draw(vb, rig, it)
    vb.prop(it, "msnap", text=_tr("앵커 스냅 임계값"))
    try:        # 색: 틀(선·눈금) / 손잡이
        from .atlas_vp import _names, vp_exists
        if rig is not None and vp_exists(rig, it):
            nm9 = _names(it)
            fb9 = rig.pose.bones.get(nm9["f"])
            hb9 = rig.pose.bones.get(nm9["h"])
            cr = vb.row(align=True)
            if fb9 is not None:
                sp = cr.split(factor=0.45, align=True)
                sp.label(text=_tr("틀 색"))
                sp.prop(fb9, "fskr_vcol", text="")
            if hb9 is not None:
                sp = cr.split(factor=0.55, align=True)
                sp.label(text=_tr("손잡이 색"))
                sp.prop(hb9, "fskr_vcol", text="")
    except Exception:
        _quiet()
    draw_pad_map(vb, it)


def draw_mini(b, rig, it):
    """④ 파츠 패널의 입 파츠: 슬라이더와 세트만 간단히."""
    if rig is None or not len(it.msets) or it.mver < 1:
        b.operator("fskr.mouth_setup", icon='ADD').uid = it.uid
        return
    c = b.column(align=True)
    for k in keys(it)[1:]:
        p = prop(it, k)
        if p in PV(rig).keys():
            c.prop(PV(rig), '["%s"]' % p, text=label(it, k), slider=True)
    if len(it.msets) > 1:
        cur = set_now(rig, it)
        r = b.row(align=True)
        for si, ms in enumerate(it.msets):
            op = r.operator("fskr.mouth_set_use", text=ms.name,
                            depress=(si == cur))
            op.uid, op.index = it.uid, si
    n = b.row()
    n.active = False
    n.scale_y = 0.8
    n.label(text=_tr("입 모양 칸은 ⑥ 입 패널에서 지정합니다"), icon='INFO')


mouth_classes = (
    FSKR_OT_mouth_from_part, FSKR_OT_mouth_create, FSKR_OT_mouth_place_fix,
    FSKR_OT_mouth_order,
    FSKR_OT_mouth_pad_slot, FSKR_OT_mouth_ex, FSKR_OT_mouth_bend0,
    FSKR_OT_mouth_setup, FSKR_OT_mouth_set_add, FSKR_OT_mouth_set_remove,
    FSKR_OT_mouth_set_use, FSKR_OT_mouth_extra_add,
    FSKR_OT_mouth_extra_remove, FSKR_OT_mouth_key, FSKR_OT_mouth_measure,
)
from . import mouth_plate as _MP          # noqa: E402
mouth_classes = mouth_classes + _MP.classes


def mouth_register():
    from .core import app_handler_add
    try:
        app_handler_add(bpy.app.handlers.load_post, _on_load)
    except Exception as e:
        print("FSKR mouth register:", e)
    try:
        from . import mouth_gz
        mouth_gz.register()
    except Exception as e:
        print("FSKR mouth gizmo:", e)
    try:      # 애드온을 갈아 끼운 직후: 열려 있는 파일의 노드도 새 버전으로
        bpy.app.timers.register(_fresh_tick, first_interval=1.2)
    except Exception:
        _quiet()
    try:      # 시트 이미지·썸네일 미리 불러오기 + 텍스처 유지
        bpy.app.timers.register(_preload_tick, first_interval=1.6)
        if not bpy.app.timers.is_registered(_keep_tick):
            bpy.app.timers.register(_keep_tick, first_interval=45.0,
                                    persistent=True)
    except Exception:
        _quiet()


def mouth_unregister():
    try:
        if bpy.app.timers.is_registered(_keep_tick):
            bpy.app.timers.unregister(_keep_tick)
    except Exception:
        pass
    try:
        from . import mouth_gz
        mouth_gz.unregister()
    except Exception:
        _quiet()
    try:
        if _on_load in bpy.app.handlers.load_post:
            bpy.app.handlers.load_post.remove(_on_load)
    except Exception:
        pass
    _ALPHA.clear()


try:
    from .core import _EN, _JA, _ZH
    for _k, _e, _j in (
            ("입 그리는 순서", "Mouth draw order", "口の描画順"),
            ("그리는 순서", "Draw order", "描画順"),
            ("앞으로", "Forward", "前へ"), ("뒤로", "Back", "後ろへ"),
            ("바로 앞: %s", "In front: %s", "すぐ前: %s"),
            ("바로 뒤: %s", "Behind: %s", "すぐ後ろ: %s"),
            ("없음 (맨 앞)", "none (frontmost)", "なし (最前面)"),
            ("없음 (맨 뒤)", "none (backmost)", "なし (最背面)"),
            ("맨 위의 '입 만들기'로 입 파츠를 만드세요",
             "Create the mouth with 'Create mouth' at the top",
             "上の「口を作る」で口パーツを作ってください")):
        _EN.setdefault(_k, _e)
        _JA.setdefault(_k, _j)
        _ZH.setdefault(_k, _e)
except Exception:
    _quiet()
