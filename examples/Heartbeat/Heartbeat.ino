void setup() {
  pinMode(13, OUTPUT);
}

void loop() {
  digitalWrite(13, HIGH);
  delay(120);
  digitalWrite(13, LOW);
  delay(160);
  digitalWrite(13, HIGH);
  delay(120);
  digitalWrite(13, LOW);
  delay(1000);
}
