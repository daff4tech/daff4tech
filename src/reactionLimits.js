'use strict';

/**
 * Quantity reaction bukan setting pengguna.
 *
 * Campaign selalu meminta maksimum yang diizinkan gateway/provider.
 * Nilai ini hanya cap keamanan internal untuk provider yang memang
 * menerima parameter quantity; gateway pool dapat menentukan jumlah
 * akhirnya sendiri (teramati API Cloud mengirim 161 reaksi), jadi
 * jumlah tampil tidak dijanjikan sama dengan cap internal ini.
 * Jangan ekspos nilai ini sebagai input UI/API/env/config.
 */
const INTERNAL_MAX_QUANTITY = 100;
const QUANTITY_MODE = 'gateway_max';

module.exports = { INTERNAL_MAX_QUANTITY, QUANTITY_MODE };
