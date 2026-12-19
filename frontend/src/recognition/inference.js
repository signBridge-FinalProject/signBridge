export const FEATURE_COUNT = 1568
export const CLASS_IDS = [52, 83, 211]
export const CLASS_LABELS = ['DOKTOR', 'HASTANE', 'YARDIM']
export const MODEL_SHA256 = '75e769786b3b853e3259b6e2ba7800cb6803f2bbb484970005a5a7f39e2bff19'
export const MODEL_VERSION = 'sb64-all365-v1'
const MODEL_SCHEMA = 'signbridge-lr-runtime/1'

export class ModelLoadError extends Error {
  constructor(message) {
    super(message)
    this.name = 'ModelLoadError'
  }
}

function finiteVector(value, length) {
  return Array.isArray(value) && value.length === length && value.every(Number.isFinite)
}

export function validateModel(model) {
  if (!model || typeof model !== 'object' || Array.isArray(model)) {
    throw new ModelLoadError('Model file must contain a JSON object.')
  }
  if (model.schema !== MODEL_SCHEMA || model.model_version !== MODEL_VERSION) {
    throw new ModelLoadError('This model schema or version is not supported.')
  }
  if (model.feature_count !== FEATURE_COUNT ||
      !Array.isArray(model.classes) || model.classes.length !== CLASS_IDS.length ||
      model.classes.some((id, index) => id !== CLASS_IDS[index]) ||
      !Array.isArray(model.labels) || model.labels.some((label, index) => label !== CLASS_LABELS[index]) ||
      model.labels.length !== CLASS_LABELS.length) {
    throw new ModelLoadError('The model feature count or class order is invalid.')
  }
  if (!finiteVector(model.scaler_mean, FEATURE_COUNT) ||
      !finiteVector(model.scaler_scale, FEATURE_COUNT) ||
      model.scaler_scale.some((scale) => scale <= 0) ||
      !Array.isArray(model.coef) || model.coef.length !== CLASS_IDS.length ||
      model.coef.some((row) => !finiteVector(row, FEATURE_COUNT)) ||
      !finiteVector(model.intercept, CLASS_IDS.length)) {
    throw new ModelLoadError('The model contains invalid or non-finite parameters.')
  }
  return model
}

function toHex(bytes) {
  return Array.from(new Uint8Array(bytes), (byte) => byte.toString(16).padStart(2, '0')).join('')
}

export async function loadModelFile(file, cryptoApi = globalThis.crypto) {
  if (!file || typeof file.arrayBuffer !== 'function') {
    throw new ModelLoadError('Select the SB-83 runtime model JSON file.')
  }
  if (!cryptoApi?.subtle?.digest) {
    throw new ModelLoadError('This browser cannot verify the model checksum.')
  }

  let bytes
  try {
    bytes = await file.arrayBuffer()
  } catch {
    throw new ModelLoadError('The selected model file could not be read.')
  }
  let checksum
  try {
    checksum = toHex(await cryptoApi.subtle.digest('SHA-256', bytes))
  } catch {
    throw new ModelLoadError('The model checksum could not be verified.')
  }
  if (checksum !== MODEL_SHA256) {
    throw new ModelLoadError('The selected model checksum does not match the SB-83 handover.')
  }

  let model
  try {
    model = JSON.parse(new TextDecoder().decode(bytes))
  } catch {
    throw new ModelLoadError('The selected model is not valid JSON.')
  }
  return validateModel(model)
}

export function predict(model, features) {
  validateModel(model)
  if ((!Array.isArray(features) && !ArrayBuffer.isView(features)) ||
      features.length !== FEATURE_COUNT ||
      Array.from(features).some((value) => !Number.isFinite(value))) {
    throw new TypeError(`Expected ${FEATURE_COUNT} finite feature values.`)
  }

  const scaled = new Float64Array(FEATURE_COUNT)
  for (let featureIndex = 0; featureIndex < FEATURE_COUNT; featureIndex++) {
    scaled[featureIndex] = (Number(features[featureIndex]) - model.scaler_mean[featureIndex]) /
      model.scaler_scale[featureIndex]
  }

  const logits = new Float64Array(CLASS_IDS.length)
  for (let classIndex = 0; classIndex < CLASS_IDS.length; classIndex++) {
    let score = model.intercept[classIndex]
    const coefficients = model.coef[classIndex]
    for (let featureIndex = 0; featureIndex < FEATURE_COUNT; featureIndex++) {
      score += coefficients[featureIndex] * scaled[featureIndex]
    }
    logits[classIndex] = score
  }

  const maximum = Math.max(...logits)
  const exponentials = Array.from(logits, (logit) => Math.exp(logit - maximum))
  const total = exponentials.reduce((sum, value) => sum + value, 0)
  const scores = exponentials.map((value) => value / total)
  let predictedIndex = 0
  for (let classIndex = 1; classIndex < scores.length; classIndex++) {
    if (scores[classIndex] > scores[predictedIndex]) predictedIndex = classIndex
  }

  return {
    classId: model.classes[predictedIndex],
    label: model.labels[predictedIndex],
    logits,
    predictedIndex,
    scaled,
    scores,
  }
}