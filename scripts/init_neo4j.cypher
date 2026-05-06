// 创建约束和索引
CREATE CONSTRAINT character_id IF NOT EXISTS
FOR (c:Character) REQUIRE c.id IS UNIQUE;

CREATE CONSTRAINT event_id IF NOT EXISTS
FOR (e:Event) REQUIRE e.id IS UNIQUE;

CREATE INDEX character_name IF NOT EXISTS
FOR (c:Character) ON (c.name);

CREATE INDEX relation_type IF NOT EXISTS
FOR ()-[r:RELATION]-() ON (r.type);

// 创建示例数据
CREATE (c1:Character {
  id: "char_001",
  name: "李世民",
  aliases: ["秦王", "二郎", "天可汗"],
  gender: "男",
  faction: "唐",
  firstAppearance: "chapter_1",
  appearance: "方面大耳，凤目龙瞳，英姿勃发",
  personalityKeywords: ["果决", "隐忍", "雄才大略", "重情重义"],
  socialClass: "皇族",
  birthYear: "598",
  importance: 5
})

CREATE (c2:Character {
  id: "char_002",
  name: "李渊",
  aliases: ["唐高祖", "陛下"],
  gender: "男",
  faction: "唐",
  firstAppearance: "chapter_1",
  appearance: "体态丰腴，面容慈祥",
  personalityKeywords: ["宽厚", "优柔", "重家族"],
  socialClass: "皇帝",
  birthYear: "566",
  importance: 4
})

CREATE (c3:Character {
  id: "char_003",
  name: "李建成",
  aliases: ["太子", "大哥"],
  gender: "男",
  faction: "唐",
  firstAppearance: "chapter_2",
  appearance: "身材修长，眉目温和",
  personalityKeywords: ["谨慎", "多疑", "守成"],
  socialClass: "皇族",
  birthYear: "589",
  importance: 4
})

CREATE (c4:Character {
  id: "char_004",
  name: "魏征",
  aliases: ["魏玄成", "郑国公"],
  gender: "男",
  faction: "唐",
  firstAppearance: "chapter_5",
  appearance: "面容清瘦，目光如炬",
  personalityKeywords: ["刚直", "敢谏", "忠诚"],
  socialClass: "大臣",
  birthYear: "580",
  importance: 4
})

CREATE (e1:Event {
  id: "evt_001",
  description: "玄武门之变",
  importance: 5,
  location: "长安玄武门",
  timeMarker: "武德九年六月初四",
  summary: "李世民在玄武门发动政变，杀死太子李建成和齐王李元吉"
})

CREATE (e2:Event {
  id: "evt_002",
  description: "贞观之治",
  importance: 5,
  location: "长安",
  timeMarker: "贞观年间",
  summary: "李世民登基后励精图治，开创盛世"
})

// 关系
CREATE (c1)-[:RELATION {
  type: "父子",
  strength: 5,
  description: "李渊是李世民的父亲",
  isTimeVariant: false,
  startTime: "598"
}]->(c2)

CREATE (c1)-[:RELATION {
  type: "兄弟",
  strength: 2,
  description: "同父异母兄弟，政治对手",
  isTimeVariant: true,
  startTime: "589",
  endTime: "626",
  evolution: "从童年亲近到政治敌对"
}]->(c3)

CREATE (c1)-[:RELATION {
  type: "君臣",
  strength: 5,
  description: "李世民赏识魏征的才能，魏征忠心辅佐",
  isTimeVariant: false,
  startTime: "626"
}]->(c4)

CREATE (c2)-[:RELATION {
  type: "父子",
  strength: 5,
  description: "李渊是李建成的父亲",
  isTimeVariant: false,
  startTime: "589"
}]->(c3)

// 事件参与
CREATE (c1)-[:PARTICIPATE {
  role: "主导者",
  motivation: "自保与夺权"
}]->(e1)

CREATE (c2)-[:PARTICIPATE {
  role: "被动参与者",
  motivation: "被迫接受"
}]->(e1)

CREATE (c3)-[:PARTICIPATE {
  role: "受害者",
  motivation: "维护太子之位"
}]->(e1)

CREATE (c1)-[:PARTICIPATE {
  role: "主导者",
  motivation: "开创盛世"
}]->(e2)

CREATE (c4)-[:PARTICIPATE {
  role: "辅佐者",
  motivation: "尽忠报国"
}]->(e2);
